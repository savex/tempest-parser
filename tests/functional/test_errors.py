from datetime import UTC, datetime

import pytest

from tempest_parser.manager.models import Result
from tempest_parser.manager.names import TestId
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports import reporter
from tempest_parser.reports.errors import (
    NO_MESSAGE,
    NO_REASON,
    ErrorEntry,
    group_by_message,
    split_message,
)

from ..conftest import PORTS, SERVERS

DATE = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("result, expected", [
    # the message is the main message; the trace gives the details and other lines
    (Result("FAIL", message="sample message",
            trace="Traceback:\n  File x\nDetails: why\nValueError: bad"),
     ("sample message", "why", ("ValueError: bad",))),
    # no message: the first other line up to its ":"; the lines stay apart
    (Result("FAIL", trace="Traceback:\n  File x\nValueError: bad\nKeyError: k"),
     ("ValueError", "", ("ValueError: bad", "KeyError: k"))),
    # a message that is a trace is read as the trace
    (Result("FAIL", message="Traceback:\nValueError: bad", trace="ignored"),
     ("ValueError", "", ("ValueError: bad",))),
    # the text up to "failure:" is dropped
    (Result("FAIL", trace="setup failure: ValueError: bad"),
     ("ValueError", "", ("ValueError: bad",))),
    # details only: the message is empty
    (Result("FAIL", trace="Details: why"), ("", "why", ())),
    # nothing to go by
    (Result("FAIL", trace="Traceback:\n  File x"), (NO_MESSAGE, "", ())),
    (Result("ERROR"), (NO_MESSAGE, "", ())),
    (Result("SKIP", message="sample reason"), ("sample reason", "", ())),
    # fixed: a skip without a reason was "Fail message can't be extracted"
    (Result("SKIP"), (NO_REASON, "", ())),
    (Result("skip", trace="  indented only"), (NO_REASON, "", ())),
])
def test_split_message(result, expected):
    assert split_message(result) == expected


def _manager():
    tm = TestsManager()
    for run in ("run1", "run2"):
        tm.add_execution(run, DATE)
    return tm


def test_group_by_message():
    tm = _manager()
    failure = Result("FAIL", 1.0, trace="ValueError: bad")
    tm.add_result("run1", TestId(SERVERS, "test_a", options="(x)"), failure)
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("OK", 1.0))
    tm.add_result("run1", TestId(PORTS, "test_c"), Result("skip", 0.0, "sample reason"))
    tm.add_result("run2", TestId(SERVERS, "test_a", options="(x)"),
                  Result("FAIL", 2.0, trace="ValueError: worse"))
    tm.add_result("run2", TestId(PORTS, "test_c"), Result("ERROR", 1.0, "setup broke"))
    groups = group_by_message(tm, ["run1", "run2"])
    assert list(groups.fails) == ["ValueError"]
    first, second = groups.fails["ValueError"]
    assert first == ErrorEntry(SERVERS, "test_a", "", "(x)", "", ("ValueError: bad",), failure)
    assert (first.time, first.slowest) == (1.0, False)
    assert second.result.time == 2.0
    assert [(e.test_class, e.test_name) for e in groups.skips["sample reason"]] == \
        [(PORTS, "test_c")]
    # fixed: ERROR results were left out
    assert [e.result.result for e in groups.errors["setup broke"]] == ["ERROR"]
    # only the runs asked for
    assert group_by_message(tm, ["run2"]).skips == {}


def test_largest_groups_first():
    tm = _manager()
    for name, message in [("test_a", "beta"), ("test_b", "alpha"), ("test_c", "gamma"),
                          ("test_d", "gamma"), ("test_e", "alpha")]:
        tm.add_result("run1", TestId(SERVERS, name), Result("FAIL", 1.0, message))
    # most tests first; groups of the same size by message
    assert list(group_by_message(tm, ["run1"]).fails) == ["alpha", "gamma", "beta"]


@pytest.mark.parametrize("report", [reporter.HTMLErrorsReport, reporter.HTMLErrorsGridReport])
def test_both_layouts_show_the_same_fields(report):
    tm = _manager()
    tm.add_result("run1", TestId(SERVERS, "test_a", "id-1111", "(ipv6)"),
                  Result("FAIL", 1.5, trace="Details: why\nValueError: bad\nKeyError: k"))
    tm.add_result("run1", TestId(PORTS, "test_b"), Result("ERROR", 0.5, "setup broke"))
    html = report()(tm)
    assert "<title>Errors report</title>" in html
    assert f"{SERVERS}.test_a(ipv6)" in html
    for field in ("id-1111", "1.50s", "why", ">ValueError: bad<", ">KeyError: k<",
                  "Unique errors: 1", "setup broke"):
        assert field in html, field


def test_blank_trace_lines_left_out():
    # fixed: a blank line in the trace made the main message ", ValueError"
    result = Result("FAIL", trace="Traceback:\n\nValueError: bad\n")
    assert split_message(result) == ("ValueError", "", ("ValueError: bad",))
