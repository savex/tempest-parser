"""Failures, errors and skips grouped by their main message, for the errors reports."""
import hashlib
import os
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from tempest_parser.const import Status
from tempest_parser.manager.models import Case, Result
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports.known_issues import KnownIssue, find_known

NO_MESSAGE = "Fail message can't be extracted"
# the main message of a skip without a reason
NO_REASON = "No reason given"

# marks of the last run's failures when the report has several runs
NEW = "new"            # not failed in the run before
RECURRING = "recurring"  # failed in the run before too
FIXED = "fixed"        # failed in the run before, passed in the last run

_FAILED = (Status.FAIL, Status.ERROR)

# an exception line: a (dotted) name, a colon and text, as Python prints the end of a trace
_EXCEPTION_LINE_RE = re.compile(r"[A-Za-z_][\w.]*: \S")

# views of the errors report: the message groups as they are, or under their exception type or
# their service
VIEWS = ("message", "exception", "service")
# the category of groups without an exception line or a service
OTHER = "Other"
# exception lines that aren't exceptions
_NOT_EXCEPTIONS = {"Details"}

# the variable parts of a message, replaced in order to make the grouping key
KEY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{32}\b", re.I), "<id>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?\b"), "<ip>"),
    (re.compile(r"'[^'\n]*'"), "'<name>'"),
    (re.compile(r'"[^"\n]*"'), '"<name>"'),
    (re.compile(r"\b\d+(?:\.\d+)?\b"), "<N>"),
)


@dataclass(frozen=True, slots=True)
class ErrorEntry:
    """One test's failure, error or skip in one run."""
    test_class: str
    test_name: str
    uuid: str
    test_options: str
    # the text after "Details: " in the trace
    trace_details: str
    # the trace's other unindented lines, except "Trace..." and blank lines
    trace_additional: tuple[str, ...]
    result: Result
    # the test's own main message (see split_message)
    message: str = ""
    # the run the result comes from
    run: str = ""
    # NEW, RECURRING or FIXED (several runs only), else ""
    mark: str = ""

    @property
    def rerun_pattern(self) -> str:
        """A regular expression for the test's id whatever its tags (`[id-...,smoke]`), for
        re-run lists (`stestr run --include-list`): ^class.name(\\[.*\\])?(options)$."""
        return f"^{re.escape(f'{self.test_class}.{self.test_name}')}(\\[.*\\])?" \
            f"{re.escape(self.test_options)}$"

    @property
    def service(self) -> str:
        return service_of(self.test_class)

    @property
    def run_file(self) -> str:
        """The run's file name (runs are named after their file or folder)."""
        return os.path.basename(self.run)

    @property
    def time(self) -> float | None:
        return self.result.time

    @property
    def slowest(self) -> bool:
        return self.result.slowest

    @property
    def trace(self) -> str:
        """The whole trace, for the folded view: the message when it is a trace."""
        if self.result.message.startswith("Trace"):
            return self.result.message.rstrip()
        return self.result.trace.rstrip()


@dataclass(slots=True)
class ErrorGroup:
    """The tests whose main messages share a grouping key (see message_key)."""
    key: str
    # the first test's main message, shown as the group's example
    example: str
    # the group's anchor in the report: the kind and a short hash of the key
    anchor: str
    tests: list[ErrorEntry] = field(default_factory=list)
    # the known issue whose pattern matches the key or the example (see mark_known)
    known: KnownIssue | None = None

    @property
    def runs(self) -> list[str]:
        """The file names of the runs the group's tests come from, in report order."""
        return list(dict.fromkeys(entry.run_file for entry in self.tests))

    @property
    def rerun_patterns(self) -> list[str]:
        """The re-run patterns of the group's tests, each once, in report order."""
        return list(dict.fromkeys(entry.rerun_pattern for entry in self.tests))

    @property
    def exception(self) -> str:
        """The exception type of the example (the last part of its dotted name), or OTHER."""
        return exception_type(self.example)

    @property
    def service(self) -> str:
        """The service most of the group's tests belong to (ties: by name), or OTHER."""
        counts = Counter(entry.service for entry in self.tests)
        return min(counts, key=lambda name: (-counts[name], name)) if counts else OTHER


Groups = dict[str, ErrorGroup]


@dataclass(slots=True)
class ErrorGroups:
    """{key: group} of the FAIL, ERROR and SKIP results; the groups with the most tests first,
    then by key. `fixed`: with several runs, the failures of the run before the last that
    passed in the last run."""
    fails: Groups = field(default_factory=dict)
    errors: Groups = field(default_factory=dict)
    skips: Groups = field(default_factory=dict)
    fixed: Groups = field(default_factory=dict)


def message_key(message: str) -> str:
    """The grouping key of a main message: uuids, hex ids, IP addresses, quoted names and numbers
    replaced by placeholders (KEY_PATTERNS)."""
    for pattern, placeholder in KEY_PATTERNS:
        message = pattern.sub(placeholder, message)
    return message


def exception_type(message: str) -> str:
    """The exception type of an exception line (`a.b.NotFound: text` -> `NotFound`), or OTHER."""
    if not _EXCEPTION_LINE_RE.match(message):
        return OTHER
    name = message.split(":", 1)[0].rsplit(".", 1)[-1]
    return OTHER if name in _NOT_EXCEPTIONS else name


def service_of(class_name: str) -> str:
    """The service of a test class: the package part after the top package and `api`
    (`tempest.api.compute.servers.test_servers.X` -> `compute`, `tempest.scenario.test_x.X`
    -> `scenario`); when that part is a test module, the top package; OTHER without a package."""
    parts = class_name.split(".")[:-1]
    if not parts:
        return OTHER
    rest = parts[1:]
    if rest and rest[0] == "api":
        rest = rest[1:]
    if rest and not rest[0].startswith("test"):
        return rest[0]
    return parts[0]


def categorize(groups: Iterable[ErrorGroup], view: str) -> list[tuple[str, list[ErrorGroup]]]:
    """[(category, groups)] of a view ("exception" or "service"): the categories with the most
    tests first, then by name, OTHER last; the groups keep their order."""
    categories: dict[str, list[ErrorGroup]] = {}
    for group in groups:
        name = group.exception if view == "exception" else group.service
        categories.setdefault(name, []).append(group)

    def order(item: tuple[str, list[ErrorGroup]]) -> tuple[bool, int, str]:
        name, members = item
        return name == OTHER, -sum(len(g.tests) for g in members), name
    return sorted(categories.items(), key=order)


def top_share(groups: ErrorGroups, count: int = 3) -> tuple[int, int]:
    """(failures in the `count` largest fail and error groups, all failures) of the report."""
    sizes = sorted((len(group.tests) for group in [*groups.fails.values(),
                                                    *groups.errors.values()]), reverse=True)
    return sum(sizes[:count]), sum(sizes)


def anchor(kind: str, key: str) -> str:
    """A stable anchor for a group: `<kind>-<first 8 hex digits of the key's SHA-1>`."""
    return f"{kind}-{hashlib.sha1(key.encode('utf-8'), usedforsecurity=False).hexdigest()[:8]}"


def split_message(result: Result) -> tuple[str, str, tuple[str, ...]]:
    """(main message, details, other lines) of a result.

    The main message is the trace's last exception line (`Name: text`) when the result has no
    message or only a `Details:` one; otherwise it is the result's message. With neither, it is the
    first other trace line up to its ":". When the trace has neither details nor other lines it is
    NO_REASON for a skip and NO_MESSAGE otherwise.
    """
    message = result.message
    if message.startswith("Trace"):
        trace = message
        message = ""
    else:
        trace = result.trace.rstrip()
    # drop the text up to "failure:" if present
    cut = trace.find("failure:")
    if cut >= 0:
        trace = trace[cut + 9:]

    details = ""
    others = []
    for line in trace.split("\n"):
        if line.startswith("Details:"):
            details = line[9:]
        elif line and not line.startswith("Trace") and not re.match(r"\s", line):
            others.append(line)
    if not message or message.startswith("Details:"):
        exceptions = [line for line in others if _EXCEPTION_LINE_RE.match(line)]
        if exceptions:
            message = exceptions[-1]
    if not message:
        if others or details:
            # the lines as one text up to its first ":" (several lines without one stay together)
            message = ", ".join(others).split(":")[0]
        else:
            message = NO_REASON if result.result.upper() == Status.SKIP else NO_MESSAGE
    return message, details, tuple(others)


def _largest_first(groups: Groups) -> Groups:
    return dict(sorted(groups.items(), key=lambda item: (-len(item[1].tests), item[0])))


def _status(result: Result | None) -> str:
    return result.result.upper() if result is not None else ""


class _Grouper:
    """Adds entries to groups by the key of their main message, with unique anchors."""

    def __init__(self) -> None:
        self.used: set[str] = set()

    def add(self, target: Groups, kind: str, class_name: str, test: Case, result: Result,
            run: str, mark: str = "") -> None:
        message, details, additional = split_message(result)
        key = message_key(message)
        group = target.get(key)
        if group is None:
            name = anchor(kind, key)
            # keys whose hashes start alike get -2, -3, ...
            unique, n = name, 1
            while unique in self.used:
                n += 1
                unique = f"{name}-{n}"
            self.used.add(unique)
            group = target[key] = ErrorGroup(key, message, unique)
        group.tests.append(ErrorEntry(class_name, test.test_name, test.uuid, test.test_options,
                                      details, additional, result, message, run, mark))


def group_by_message(tm: TestsManager, runs: Sequence[str]) -> ErrorGroups:
    """The FAIL, ERROR and SKIP results of the given runs grouped by the key of their main message
    (see split_message and message_key). Groups with the most tests come first; in a group, runs
    are in the order given, then classes and tests as stored.

    With several runs, the last run's failures (FAIL or ERROR) are marked NEW or RECURRING by the
    run before it, and that run's failures that are OK in the last run are grouped in `fixed`."""
    groups = ErrorGroups()
    kinds = {Status.FAIL: ("fail", groups.fails), Status.ERROR: ("error", groups.errors),
             Status.SKIP: ("skip", groups.skips)}
    grouper = _Grouper()
    last, before = (runs[-1], runs[-2]) if len(runs) > 1 else ("", "")
    for run in runs:
        for class_name, tests in tm.tests.items():
            for test in tests:
                result = test.results.get(run)
                status = _status(result)
                if result is None or status not in kinds:
                    continue
                mark = ""
                if run == last and status in _FAILED:
                    mark = RECURRING if _status(test.results.get(before)) in _FAILED else NEW
                kind, target = kinds[Status(status)]
                grouper.add(target, kind, class_name, test, result, run, mark)
    if last:
        for class_name, tests in tm.tests.items():
            for test in tests:
                previous = test.results.get(before)
                if (previous is not None and _status(previous) in _FAILED
                        and _status(test.results.get(last)) == Status.OK):
                    grouper.add(groups.fixed, FIXED, class_name, test, previous, before, FIXED)
    return ErrorGroups(_largest_first(groups.fails), _largest_first(groups.errors),
                       _largest_first(groups.skips), _largest_first(groups.fixed))


def mark_known(groups: ErrorGroups, issues: tuple[KnownIssue, ...]) -> None:
    """Set each fail and error group's known issue: the first whose pattern is found in the
    group's key or example."""
    for group in [*groups.fails.values(), *groups.errors.values()]:
        group.known = find_known(issues, group.key, group.example)


def error_groups(tm: TestsManager, runs: Sequence[str],
                 known_issues: tuple[KnownIssue, ...] | None = None) -> ErrorGroups:
    """group_by_message, with the fail and error groups marked by the known issues if given."""
    groups = group_by_message(tm, runs)
    if known_issues is not None:
        mark_known(groups, known_issues)
    return groups
