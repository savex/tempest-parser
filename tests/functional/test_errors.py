import json
import os
import re
from datetime import UTC, datetime
from html import unescape as html_unescape

import pytest

from tempest_parser.manager.models import Result
from tempest_parser.manager.names import TestId
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.parser.tempest_log_parser import TempestLogParser
from tempest_parser.reports import reporter
from tempest_parser.reports.errors import (
    FIXED,
    NEW,
    NO_MESSAGE,
    NO_REASON,
    OTHER,
    RECURRING,
    ErrorEntry,
    anchor,
    categorize,
    exception_type,
    group_by_message,
    mark_known,
    message_key,
    service_of,
    split_message,
    top_share,
)
from tempest_parser.reports.known_issues import KnownIssue

from ..conftest import DATA_DIR, PORTS, SERVERS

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
                               "ValueError: bad", "run1")
    assert (first.time, first.slowest, first.trace) == (1.0, False, "ValueError: bad")
    assert groups.fails["ValueError: worse"].tests[0].result.time == 2.0
    assert [(e.test_class, e.test_name) for e in groups.skips["sample reason"].tests] == \
        [(PORTS, "test_c")]
    # fixed: ERROR results were left out
    assert [e.result.result for e in groups.errors["setup broke"].tests] == ["ERROR"]
    # only the runs asked for
    assert group_by_message(tm, ["run2"]).skips == {}


def _trending(count):
    """The first `count` runs of tests/data/trending."""
    tm = TestsManager()
    folder = os.path.join(DATA_DIR, "trending")
    for name in sorted(os.listdir(folder))[:count]:
        with open(os.path.join(folder, name), encoding="utf-8") as stream:
            TempestLogParser(tm, stream).parse()
    return tm, [run.name for run in tm.get_sorted_executions()]


def _marks(groups):
    return sorted((entry.test_name, entry.run_file, entry.mark)
                  for kind in (groups.fails, groups.errors, groups.skips, groups.fixed)
                  for group in kind.values() for entry in group.tests if entry.mark)


def test_marks_of_the_last_run():
    tm, runs = _trending(2)
    groups = group_by_message(tm, runs)
    # run_2 against run_1: failed in both, failed in run_2 only, failed in run_1 and passed now
    assert _marks(groups) == [
        ("test_create_delete_subnet_with_dhcp_enabled", "run_2.log", NEW),
        ("test_update_server_name_in_stop_state", "run_2.log", RECURRING),
        ("test_update_subnet_gw_dns_host_routes_dhcp", "run_1.log", FIXED),
    ]
    # the fixed failure is grouped by its message in the run before
    (fixed,) = groups.fixed.values()
    assert fixed.anchor.startswith("fixed-") and fixed.example.startswith("MismatchError")
    # a group lists the runs its tests come from
    timeout = groups.fails["TimeoutException: Request timed out"]
    assert timeout.runs == ["run_1.log", "run_2.log"]


def test_marks_of_the_folder():
    tm, runs = _trending(4)
    assert _marks(group_by_message(tm, runs)) == [
        ("test_create_delete_subnet_with_dhcp_enabled", "run_4.log", NEW),
        ("test_delete_user", "run_4.log", NEW),
        ("test_get_updated_quotas", "run_3.log", FIXED),
    ]


def test_one_run_has_no_marks():
    tm, runs = _trending(4)
    groups = group_by_message(tm, runs[-1:])
    assert _marks(groups) == [] and groups.fixed == {}


def test_mark_known():
    tm = _manager()
    tm.add_result("run1", TestId(SERVERS, "test_a"),
                  Result("FAIL", 1.0, trace="NotFound: Server 10.0.0.1"))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("ERROR", 1.0, "setup broke"))
    tm.add_result("run1", TestId(PORTS, "test_c"), Result("SKIP", 0.0, "setup broke"))
    groups = group_by_message(tm, ["run1"])
    by_key = KnownIssue(re.compile(r"Server <ip>"), "https://bugs.example.com/1", 1)
    by_example = KnownIssue(re.compile(r"10\.0\.0\.1"), "", 2)
    mark_known(groups, (by_key, by_example))
    assert groups.fails["NotFound: Server <ip>"].known is by_key
    assert groups.errors["setup broke"].known is None
    # skips aren't matched
    assert groups.skips["setup broke"].known is None
    mark_known(groups, (by_example,))
    assert groups.fails["NotFound: Server <ip>"].known is by_example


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


@pytest.mark.parametrize("report", [reporter.HTMLErrorsReport, reporter.HTMLErrorsGridReport])
def test_known_and_unknown_marks(report):
    tm = _manager()
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result("FAIL", 1.0, "known <one>"))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("FAIL", 1.0, "known two"))
    tm.add_result("run1", TestId(SERVERS, "test_c"), Result("ERROR", 1.0, "new problem"))
    issues = (KnownIssue(re.compile("one"), "https://bugs.example.com/1?a=1&b=2", 1),
              KnownIssue(re.compile("two"), "sample-bug-2", 2),
              KnownIssue(re.compile("neither"), "javascript:alert(1)", 3))
    html = report(issues)(tm)
    # a web link is a link, other text is shown as is
    assert ('<span class="mark known">known: <a href="https://bugs.example.com/1?a=1&amp;b=2">'
            'https://bugs.example.com/1?a=1&amp;b=2</a></span>') in html
    assert '<span class="mark known">known: sample-bug-2</span>' in html
    assert html.count('<span class="mark unknown">unknown</span>') == 1
    assert 'href="javascript' not in html
    # without known issues: no marks
    plain = report()(tm)
    assert 'class="mark ' not in plain


@pytest.mark.parametrize("report", [reporter.HTMLErrorsReport, reporter.HTMLErrorsGridReport])
def test_several_runs_in_the_report(report):
    tm, _ = _trending(2)
    html = report()(tm)
    for text in ('<span class="mark new">new</span>',
                 '<span class="mark recurring">recurring</span>',
                 '<span class="mark fixed">fixed</span>', "<h2>Fixed: 1</h2>",
                 "run_1.log, run_2.log", '<span class="run">run_2.log</span>'):
        assert text in html, text
    # one run: no Fixed section, no run names in the groups
    single, _ = _trending(1)
    html = report()(single)
    assert "Fixed" not in html and 'class="run"' not in html


def test_blank_trace_lines_left_out():
    # fixed: a blank line in the trace made the main message ", ValueError"
    result = Result("FAIL", trace="Traceback:\n\nValueError: bad\n")
    assert split_message(result) == ("ValueError: bad", "", ("ValueError: bad",))


@pytest.mark.parametrize("message, expected", [
    ("NotFound: Object not found", "NotFound"),
    ("testtools.matchers._impl.MismatchError: 1 != 2", "MismatchError"),
    ("Details: 1 != 2\n", OTHER),
    ("Network extension ports is not enabled", OTHER),
    ("skipped:\nNone", OTHER),
])
def test_exception_type(message, expected):
    assert exception_type(message) == expected


@pytest.mark.parametrize("class_name, expected", [
    (SERVERS, "compute"),
    (PORTS, "network"),
    ("tempest.scenario.test_minimum_basic.TestMinimumBasicScenario", "scenario"),
    ("neutron_tempest_plugin.api.test_ports.PortsTest", "neutron_tempest_plugin"),
    ("tests.e2e.Suite", "e2e"),
    ("Suite", OTHER),
])
def test_service_of(class_name, expected):
    assert service_of(class_name) == expected


def test_categorize():
    tm = _manager()
    for cls, name, trace in [
            (SERVERS, "test_a", "NotFound: a"), (SERVERS, "test_b", "NotFound: b"),
            (PORTS, "test_c", "Conflict: c"), (PORTS, "test_d", "Conflict: c"),
            (PORTS, "test_e", "Conflict: c"), ("Suite", "test_f", "no exception here")]:
        tm.add_result("run1", TestId(cls, name), Result("FAIL", 1.0, trace=trace))
    groups = group_by_message(tm, ["run1"]).fails
    by_exception = categorize(groups.values(), "exception")
    # the categories with the most tests first, OTHER last; groups keep their order
    assert [(name, [g.key for g in members]) for name, members in by_exception] == [
        ("Conflict", ["Conflict: c"]),
        ("NotFound", ["NotFound: a", "NotFound: b"]),
        (OTHER, ["no exception here"]),
    ]
    assert [name for name, _ in categorize(groups.values(), "service")] == \
        ["network", "compute", OTHER]


def test_group_service_is_the_most_common():
    tm = _manager()
    for cls, name in [(SERVERS, "test_a"), (PORTS, "test_b"), (PORTS, "test_c")]:
        tm.add_result("run1", TestId(cls, name), Result("FAIL", 1.0, "same"))
    assert group_by_message(tm, ["run1"]).fails["same"].service == "network"


def test_top_share():
    tm = _manager()
    for i, message in enumerate("aaaabbbccde"):
        tm.add_result("run1", TestId(SERVERS, f"test_{i}"), Result("FAIL", 1.0, message))
    tm.add_result("run1", TestId(PORTS, "test_x"), Result("ERROR", 1.0, "e"))
    tm.add_result("run1", TestId(PORTS, "test_y"), Result("SKIP", 1.0, "s"))
    # a: 4, b: 3, c: 2 of 12 failures (fails and errors; skips don't count)
    assert top_share(group_by_message(tm, ["run1"])) == (9, 12)
    assert top_share(group_by_message(_manager(), ["run1"])) == (0, 0)


def test_rerun_patterns():
    tm = _manager()
    tm.add_result("run1", TestId(SERVERS, "test_a", "id-1", "(ipv6)", ("smoke",)),
                  Result("FAIL", 1.0, "boom"))
    tm.add_result("run2", TestId(SERVERS, "test_a", "id-1", "(ipv6)", ("smoke",)),
                  Result("FAIL", 1.0, "boom"))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("FAIL", 1.0, "boom"))
    group = group_by_message(tm, ["run1", "run2"]).fails["boom"]
    # one pattern per test, whatever the run
    first, second = group.rerun_patterns
    assert first == r"^tempest\.api\.compute\.servers\.test_servers\.ServersTestJSON\.test_a" \
        r"(\[.*\])?\(ipv6\)$"
    # a pattern finds the test's id with or without its tags, and no other test
    for test_id, found in [(f"{SERVERS}.test_a[id-1,smoke](ipv6)", True),
                           (f"{SERVERS}.test_a(ipv6)", True),
                           (f"{SERVERS}.test_a[id-1]", False),
                           (f"{SERVERS}.test_ab(ipv6)", False)]:
        assert bool(re.search(first, test_id)) is found, test_id
    assert re.search(second, f"{SERVERS}.test_b[id-2,gate]")
    assert not re.search(second, f"{SERVERS}.test_b_other")


@pytest.mark.parametrize("report", [reporter.HTMLErrorsReport, reporter.HTMLErrorsGridReport])
def test_run_summary(report):
    tm, _ = _trending(4)
    html = report()(tm)
    assert re.search(r'<span class="file">run_4\.log</span> &middot; [^:]+:\d\d [A-Z]+: '
                     r'29 passed, 2 failed, 0 errors, 1 skipped</li>', html)
    assert "The 3 largest failure groups hold 5 of 7 failures (71%)." in html
    # no failures: no share
    tm2 = TestsManager()
    tm2.add_execution("run1", DATE)
    tm2.add_result("run1", TestId(SERVERS, "test_a"), Result("OK", 1.0))
    assert "largest failure groups" not in report()(tm2)


def test_table_layout_view_headings():
    tm, _ = _trending(4)
    html = reporter.HTMLErrorsReport(view="exception")(tm)
    fails = html[html.index("Unique fails"):html.index("Unique errors")]
    assert re.findall(r'<h3 class="category">(\w+)</h3>', fails) == \
        ["Conflict", "MismatchError", "TimeoutException", "NotFound"]
    html = reporter.HTMLErrorsReport(view="service")(tm)
    fails = html[html.index("Unique fails"):html.index("Unique errors")]
    assert re.findall(r'<h3 class="category">(\w+)</h3>', fails) == \
        ["compute", "network", "identity"]
    assert '<h3 class="category">' not in reporter.HTMLErrorsReport()(tm)


def test_grid_layout_views_and_rerun_lists():
    tm, runs = _trending(4)
    html = reporter.HTMLErrorsGridReport(view="service")(tm)
    groups = group_by_message(tm, runs)
    # each section has its views as anchors; the switch starts on the view asked for
    start = html.index('<section class="kind fail"')
    section = html[start:html.index('<section class="kind error"')]
    views = json.loads(re.search(r'<script type="application/json" class="views">(.*?)</script>',
                                 section).group(1))
    assert views["service"] == [[name, [g.anchor for g in members]]
                                for name, members in categorize(groups.fails.values(), "service")]
    assert list(views) == ["exception", "service"]
    assert '<option value="service" selected>' in html
    # each group carries the re-run patterns of its tests
    for group in groups.fails.values():
        found = re.search(rf'id="{group.anchor}" data-rerun="([^"]*)"', html).group(1)
        assert html_unescape(found).split("\n") == group.rerun_patterns
    assert html.count('class="copy-rerun"') == html.count('class="download-rerun"') == \
        sum(len(kind) for kind in (groups.fails, groups.errors, groups.skips, groups.fixed))


def test_unknown_view():
    with pytest.raises(ValueError, match="Unknown view: nope"):
        reporter.HTMLErrorsReport(view="nope")
