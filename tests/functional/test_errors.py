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
    anchor,
    group_by_message,
    message_key,
    split_message,
)

from ..conftest import PORTS, SERVERS

DATE = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize("result, expected", [
    # the message is the main message; the trace gives the details and other lines
    (Result("FAIL", message="sample message",
            trace="Traceback:\n  File x\nDetails: why\nValueError: bad"),
     ("sample message", "why", ("ValueError: bad",))),
    # no message: the trace's last exception line; the lines stay apart
    (Result("FAIL", trace="Traceback:\n  File x\nValueError: bad\nKeyError: k"),
     ("KeyError: k", "", ("ValueError: bad", "KeyError: k"))),
    # a Details: message gives way to the exception line; the details are the second line
    (Result("FAIL", message="Details: {u'message': u'gone'}\n",
            trace="Traceback:\n  File x\nNotFound: Object not found\n"
                  "Details: {u'message': u'gone'}"),
     ("NotFound: Object not found", "{u'message': u'gone'}", ("NotFound: Object not found",))),
    (Result("FAIL", message="Details: 1 != 2\n",
            trace="Traceback:\ntesttools.matchers._impl.MismatchError: 1 != 2\nDetails: 1 != 2"),
     ("testtools.matchers._impl.MismatchError: 1 != 2", "1 != 2",
      ("testtools.matchers._impl.MismatchError: 1 != 2",))),
    # without an exception line: as before
    (Result("FAIL", message="Details: 1 != 2\n", trace="Traceback:\n  File x\nDetails: 1 != 2"),
     ("Details: 1 != 2\n", "1 != 2", ())),
    (Result("FAIL", trace="Traceback:\n  File x\nsomething broke\nat the end: why"),
     ("something broke, at the end", "", ("something broke", "at the end: why"))),
    # a message that is a trace is read as the trace
    (Result("FAIL", message="Traceback:\nValueError: bad", trace="ignored"),
     ("ValueError: bad", "", ("ValueError: bad",))),
    # the text up to "failure:" is dropped
    (Result("FAIL", trace="setup failure: ValueError: bad"),
     ("ValueError: bad", "", ("ValueError: bad",))),
    # fixed: a trace starting with "failure:" (jUnit XML) kept that line as the main message
    (Result("FAIL", trace="failure:\nTraceback:\n  File x\nAssertionError: 1 != 2"),
     ("AssertionError: 1 != 2", "", ("AssertionError: 1 != 2",))),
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
    assert list(groups.fails) == ["ValueError: bad", "ValueError: worse"]
    (first,) = groups.fails["ValueError: bad"].tests
    assert first == ErrorEntry(SERVERS, "test_a", "", "(x)", "", ("ValueError: bad",), failure,
                               "ValueError: bad")
    assert (first.time, first.slowest, first.trace) == (1.0, False, "ValueError: bad")
    assert groups.fails["ValueError: worse"].tests[0].result.time == 2.0
    assert [(e.test_class, e.test_name) for e in groups.skips["sample reason"].tests] == \
        [(PORTS, "test_c")]
    # fixed: ERROR results were left out
    assert [e.result.result for e in groups.errors["setup broke"].tests] == ["ERROR"]
    # only the runs asked for
    assert group_by_message(tm, ["run2"]).skips == {}


def test_largest_groups_first():
    tm = _manager()
    for name, message in [("test_a", "beta"), ("test_b", "alpha"), ("test_c", "gamma"),
                          ("test_d", "gamma"), ("test_e", "alpha")]:
        tm.add_result("run1", TestId(SERVERS, name), Result("FAIL", 1.0, message))
    # most tests first; groups of the same size by message
    assert list(group_by_message(tm, ["run1"]).fails) == ["alpha", "gamma", "beta"]


@pytest.mark.parametrize("message, key", [
    ("Server 0b3c5d2e-1f4a-4b6c-8d9e-0a1b2c3d4e5f not found",
     "Server <uuid> not found"),
    ("Object <*errors.errorString | 0xc000123>", "Object <*errors.errorString | <id>>"),
    ("Could not find user 9f86d081884c7d659a2feaa0c55ad015", "Could not find user <id>"),
    ("Address 10.0.0.254 in use", "Address <ip> in use"),
    ("Subnet 10.0.0.0/24 is full", "Subnet <ip> is full"),
    ("'10.0.0.254' != '10.0.0.1'", "'<name>' != '<name>'"),
    ('Volume "sample-volume" is busy', 'Volume "<name>" is busy'),
    ("Server sample-server-1 failed to reach SHUTOFF status within 196 s",
     "Server sample-server-<N> failed to reach SHUTOFF status within <N> s"),
    ("Timed out after 1.5 seconds", "Timed out after <N> seconds"),
    # names with digits inside and messages without variable parts keep their text
    ("test_a1 failed: AssertionError", "test_a1 failed: AssertionError"),
    ("Network extension ports is not enabled", "Network extension ports is not enabled"),
])
def test_message_key(message, key):
    assert message_key(message) == key


def test_messages_differing_in_ids_share_a_group():
    tm = _manager()
    for name, server in [("test_a", "0b3c5d2e-1f4a-4b6c-8d9e-0a1b2c3d4e5f"),
                         ("test_b", "1c4d6e3f-2a5b-4c7d-9e0f-1b2c3d4e5f6a")]:
        tm.add_result("run1", TestId(SERVERS, name),
                      Result("FAIL", 1.0, trace=f"NotFound: Server {server} not found"))
    groups = group_by_message(tm, ["run1"]).fails
    assert list(groups) == ["NotFound: Server <uuid> not found"]
    group = groups["NotFound: Server <uuid> not found"]
    # the first test's message is the example; each test keeps its own
    assert group.example == "NotFound: Server 0b3c5d2e-1f4a-4b6c-8d9e-0a1b2c3d4e5f not found"
    assert [e.message for e in group.tests] == [
        "NotFound: Server 0b3c5d2e-1f4a-4b6c-8d9e-0a1b2c3d4e5f not found",
        "NotFound: Server 1c4d6e3f-2a5b-4c7d-9e0f-1b2c3d4e5f6a not found"]


def test_group_anchors_are_stable():
    tm = _manager()
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result("FAIL", 1.0, "boom"))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("SKIP", 0.0, "boom"))
    groups = group_by_message(tm, ["run1"])
    # the kind and the first 8 hex digits of the key's SHA-1, the same on every run
    assert groups.fails["boom"].anchor == "fail-c53d2f1a" == anchor("fail", "boom")
    assert groups.skips["boom"].anchor == "skip-c53d2f1a"
    assert group_by_message(tm, ["run1"]).fails["boom"].anchor == "fail-c53d2f1a"


def test_anchor_collisions_get_a_suffix(monkeypatch):
    monkeypatch.setattr("tempest_parser.reports.errors.anchor", lambda kind, key: f"{kind}-same")
    tm = _manager()
    for name, message in [("test_a", "alpha"), ("test_b", "beta"), ("test_c", "gamma")]:
        tm.add_result("run1", TestId(SERVERS, name), Result("FAIL", 1.0, message))
    groups = group_by_message(tm, ["run1"]).fails
    assert [g.anchor for g in groups.values()] == ["fail-same", "fail-same-2", "fail-same-3"]


def test_trace_of_a_message_that_is_a_trace():
    entry = ErrorEntry(SERVERS, "test_a", "", "", "", (),
                       Result("FAIL", message="Traceback:\nValueError: bad\n", trace="other"))
    assert entry.trace == "Traceback:\nValueError: bad"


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


@pytest.mark.parametrize("report", [reporter.HTMLErrorsReport, reporter.HTMLErrorsGridReport])
def test_folded_traces_and_group_links(report):
    tm = _manager()
    trace = "Traceback (most recent call last):\n  File \"x.py\", line 1\nNotFound: Server 10.0.0.1"
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result("FAIL", 1.0, trace=trace))
    html = report()(tm)
    key = "NotFound: Server <ip>"
    name = anchor("fail", key)
    # the key, its example, an anchor and a link to it
    assert "NotFound: Server &lt;ip&gt;" in html
    assert '<span class="example">NotFound: Server 10.0.0.1</span>' in html
    assert f'id="{name}"' in html and f'href="#{name}"' in html
    # the whole trace, folded
    assert ('<details class="trace"><summary>Trace</summary><pre>Traceback (most recent call '
            'last):\n  File &#34;x.py&#34;, line 1\nNotFound: Server 10.0.0.1</pre></details>'
            ) in html
    # the same input gives the same anchors
    assert report()(tm) == html


def test_blank_trace_lines_left_out():
    # fixed: a blank line in the trace made the main message ", ValueError"
    result = Result("FAIL", trace="Traceback:\n\nValueError: bad\n")
    assert split_message(result) == ("ValueError: bad", "", ("ValueError: bad",))
