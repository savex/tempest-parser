"""Failures, errors and skips grouped by their main message, for the errors reports."""
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from tempest_parser.const import Status
from tempest_parser.manager.models import Result
from tempest_parser.manager.test_manager import TestsManager

NO_MESSAGE = "Fail message can't be extracted"
# the main message of a skip without a reason
NO_REASON = "No reason given"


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

    @property
    def time(self) -> float | None:
        return self.result.time

    @property
    def slowest(self) -> bool:
        return self.result.slowest


Groups = dict[str, list[ErrorEntry]]


@dataclass(slots=True)
class ErrorGroups:
    """{main message: [entry]} of the FAIL, ERROR and SKIP results; the groups with the most
    tests first, then by message."""
    fails: Groups = field(default_factory=dict)
    errors: Groups = field(default_factory=dict)
    skips: Groups = field(default_factory=dict)


def split_message(result: Result) -> tuple[str, str, tuple[str, ...]]:
    """(main message, details, other lines) of a result.

    The main message is the result's message; when it is empty (or is a trace) it is the first
    other trace line up to its ":". When the trace has neither details nor other lines it is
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
    if cut > 0:
        trace = trace[cut + 9:]

    details = ""
    others = []
    for line in trace.split("\n"):
        if line.startswith("Details:"):
            details = line[9:]
        elif line and not line.startswith("Trace") and not re.match(r"\s", line):
            others.append(line)
    if not message:
        if others or details:
            # the lines as one text up to its first ":" (several lines without one stay together)
            message = ", ".join(others).split(":")[0]
        else:
            message = NO_REASON if result.result.upper() == Status.SKIP else NO_MESSAGE
    return message, details, tuple(others)


def _largest_first(groups: Groups) -> Groups:
    return dict(sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])))


def group_by_message(tm: TestsManager, runs: Iterable[str]) -> ErrorGroups:
    """The FAIL, ERROR and SKIP results of the given runs grouped by their main message (see
    split_message). Groups with the most tests come first; in a group, runs are in the order
    given, then classes and tests as stored."""
    groups = ErrorGroups()
    for run in runs:
        for class_name, tests in tm.tests.items():
            for test in tests:
                result = test.results.get(run)
                if result is None:
                    continue
                status = result.result.upper()
                if status == Status.FAIL:
                    target = groups.fails
                elif status == Status.ERROR:
                    target = groups.errors
                elif status == Status.SKIP:
                    target = groups.skips
                else:
                    continue
                message, details, additional = split_message(result)
                target.setdefault(message, []).append(ErrorEntry(
                    class_name, test.test_name, test.uuid, test.test_options, details,
                    additional, result))
    return ErrorGroups(_largest_first(groups.fails), _largest_first(groups.errors),
                       _largest_first(groups.skips))
