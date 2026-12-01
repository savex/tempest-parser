"""Failures, errors and skips grouped by their main message, for the errors reports."""
import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from tempest_parser.const import Status
from tempest_parser.manager.models import Result
from tempest_parser.manager.test_manager import TestsManager

NO_MESSAGE = "Fail message can't be extracted"
# the main message of a skip without a reason
NO_REASON = "No reason given"

# an exception line: a (dotted) name, a colon and text, as Python prints the end of a trace
_EXCEPTION_LINE_RE = re.compile(r"[A-Za-z_][\w.]*: \S")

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


Groups = dict[str, ErrorGroup]


@dataclass(slots=True)
class ErrorGroups:
    """{key: group} of the FAIL, ERROR and SKIP results; the groups with the most tests first,
    then by key."""
    fails: Groups = field(default_factory=dict)
    errors: Groups = field(default_factory=dict)
    skips: Groups = field(default_factory=dict)


def message_key(message: str) -> str:
    """The grouping key of a main message: uuids, hex ids, IP addresses, quoted names and numbers
    replaced by placeholders (KEY_PATTERNS)."""
    for pattern, placeholder in KEY_PATTERNS:
        message = pattern.sub(placeholder, message)
    return message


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


def group_by_message(tm: TestsManager, runs: Iterable[str]) -> ErrorGroups:
    """The FAIL, ERROR and SKIP results of the given runs grouped by the key of their main message
    (see split_message and message_key). Groups with the most tests come first; in a group, runs
    are in the order given, then classes and tests as stored."""
    groups = ErrorGroups()
    kinds = {Status.FAIL: ("fail", groups.fails), Status.ERROR: ("error", groups.errors),
             Status.SKIP: ("skip", groups.skips)}
    used: set[str] = set()
    for run in runs:
        for class_name, tests in tm.tests.items():
            for test in tests:
                result = test.results.get(run)
                if result is None or result.result.upper() not in kinds:
                    continue
                kind, target = kinds[Status(result.result.upper())]
                message, details, additional = split_message(result)
                key = message_key(message)
                group = target.get(key)
                if group is None:
                    name = anchor(kind, key)
                    # keys whose hashes start alike get -2, -3, ...
                    unique, n = name, 1
                    while unique in used:
                        n += 1
                        unique = f"{name}-{n}"
                    used.add(unique)
                    group = target[key] = ErrorGroup(key, message, unique)
                group.tests.append(ErrorEntry(
                    class_name, test.test_name, test.uuid, test.test_options, details,
                    additional, result, message))
    return ErrorGroups(_largest_first(groups.fails), _largest_first(groups.errors),
                       _largest_first(groups.skips))
