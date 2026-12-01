from datetime import UTC, datetime

import pytest

from tempest_parser.manager.models import Result
from tempest_parser.manager.names import TestId
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports.errors import NO_MESSAGE, ErrorEntry, group_by_message, split_message

from ..conftest import PORTS, SERVERS


@pytest.mark.parametrize("result, expected", [
    # the message is the main message; the trace gives the details and other lines
    (Result("FAIL", message="sample message",
            trace="Traceback:\n  File x\nDetails: why\nValueError: bad"),
     ("sample message", "why", "ValueError: bad")),
    # no message: the first other line up to its ":"
    (Result("FAIL", trace="Traceback:\n  File x\nValueError: bad\nKeyError: k"),
     ("ValueError", "", "ValueError: bad, KeyError: k")),
    # a message that is a trace is read as the trace
    (Result("FAIL", message="Traceback:\nValueError: bad", trace="ignored"),
     ("ValueError", "", "ValueError: bad")),
    # the text up to "failure:" is dropped
    (Result("FAIL", trace="setup failure: ValueError: bad"), ("ValueError", "", "ValueError: bad")),
    # details only: the message is empty
    (Result("FAIL", trace="Details: why"), ("", "why", "")),
    # nothing to go by
    (Result("FAIL", trace="Traceback:\n  File x"), (NO_MESSAGE, "", "")),
    (Result("SKIP", message="sample reason"), ("sample reason", "", "")),
])
def test_split_message(result, expected):
    assert split_message(result) == expected


def test_group_by_message():
    tm = TestsManager()
    for run in ("run1", "run2"):
        tm.add_execution(run, datetime(2026, 1, 1, tzinfo=UTC))
    failure = Result("FAIL", 1.0, trace="ValueError: bad")
    tm.add_result("run1", TestId(SERVERS, "test_a", options="(x)"), failure)
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("OK", 1.0))
    tm.add_result("run1", TestId(PORTS, "test_c"), Result("skip", 0.0, "sample reason"))
    tm.add_result("run2", TestId(SERVERS, "test_a", options="(x)"),
                  Result("FAIL", 2.0, trace="ValueError: worse"))
    tm.add_result("run2", TestId(PORTS, "test_c"), Result("ERROR", 1.0, "not grouped"))
    groups = group_by_message(tm, ["run1", "run2"])
    assert list(groups.fails) == ["ValueError"]
    first, second = groups.fails["ValueError"]
    assert first == ErrorEntry(SERVERS, "test_a", "", "(x)", "", "ValueError: bad", failure)
    assert (first.time, first.slowest) == (1.0, False)
    assert second.result.time == 2.0
    assert [(e.test_class, e.test_name) for e in groups.skips["sample reason"]] == \
        [(PORTS, "test_c")]
    # only the runs asked for
    assert group_by_message(tm, ["run2"]).skips == {}
