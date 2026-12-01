"""Failures and skips grouped by their main message, for the errors reports."""
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from tempest_parser.const import Status
from tempest_parser.manager.models import Result
from tempest_parser.manager.test_manager import TestsManager

NO_MESSAGE = "Fail message can't be extracted"


@dataclass(frozen=True, slots=True)
class ErrorEntry:
    """One test's failure or skip in one run."""
    test_class: str
    test_name: str
    uuid: str
    test_options: str
    # the text after "Details: " in the trace
    trace_details: str
    # the trace's other unindented lines, except "Trace..." lines, joined with ", "
    trace_additional: str
    result: Result

    @property
    def time(self) -> float | None:
        return self.result.time

    @property
    def slowest(self) -> bool:
        return self.result.slowest


@dataclass(slots=True)
class ErrorGroups:
    """{main message: [entry]} of the failures and of the skips, in the order first seen."""
    fails: dict[str, list[ErrorEntry]] = field(default_factory=dict)
    skips: dict[str, list[ErrorEntry]] = field(default_factory=dict)


def split_message(result: Result) -> tuple[str, str, str]:
    """(main message, details, other lines) of a result.

    The main message is the result's message; when it is empty (or is a trace) it is the first
    other trace line up to its ":", or NO_MESSAGE when the trace has neither details nor other
    lines.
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
        elif not line.startswith("Trace") and not re.match(r"\s", line):
            others.append(line)
    additional = ", ".join(others)

    if not message:
        message = additional.split(":")[0] if additional or details else NO_MESSAGE
    return message, details, additional


def group_by_message(tm: TestsManager, runs: Iterable[str]) -> ErrorGroups:
    """The FAIL and SKIP results of the given runs grouped by their main message (see
    split_message); runs in the order given, then classes and tests as stored."""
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
                elif status == Status.SKIP:
                    target = groups.skips
                else:
                    continue
                message, details, additional = split_message(result)
                target.setdefault(message, []).append(ErrorEntry(
                    class_name, test.test_name, test.uuid, test.test_options, details,
                    additional, result))
    return groups
