import csv
import io
import json
import os
import re
from datetime import UTC, datetime

import pytest

from tempest_parser.manager.importers import JSONImporter, XMLImporter
from tempest_parser.manager.models import Result
from tempest_parser.manager.names import TestId
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports import reporter
from tempest_parser.reports.csv_reporter import CSVReporter
from tempest_parser.reports.json_reporter import JSONReporter, failing_results

from ..conftest import PORTS, SERVERS

DATE = datetime(2026, 1, 1, tzinfo=UTC)


def _manager(path, required=None):
    tm = TestsManager()
    if required:
        tm.add_required(required)
    with open(path) as source:
        XMLImporter(tm, source).parse()
    return tm


def test_trending_report(data_file):
    tm = _manager(data_file("tempest.xml"))
    html = reporter.HTMLTrendingReport()(tm, detailed=True)
    assert SERVERS in html
    assert "test_delete_server" in html
    assert "tempest.xml" in html


def test_trending_report_escapes_messages(data_file):
    tm = _manager(data_file("tempest.xml"))
    html = reporter.HTMLTrendingReport()(tm, detailed=True)
    assert "&lt;ports&gt;" in html
    assert "<ports>" not in html


def test_reports_do_not_change_results(data_file):
    tm = _manager(data_file("tempest.xml"))
    reporter.HTMLTrendingReport()(tm)
    reporter.HTMLTrendingReport()(tm)
    skip = next(t for t in tm.tests[PORTS] if t.test_name == "test_list_ports")
    message = next(iter(skip.results.values())).message
    assert "<ports>" in message


def test_errors_report_groups_messages(data_file):
    tm = _manager(data_file("tempest.xml"))
    html = reporter.HTMLErrorsReport()(tm)
    assert "AssertionError" in html
    assert "&lt;ports&gt;" in html


def test_errors_grid_report():
    html = reporter.HTMLErrorsGridReport()(_two_runs())
    assert "<table" not in html and "<td" not in html
    # run1: test_b failed ("boom"), test_c skipped in run2 ("why"); one group each, and test_b
    # passed in run2, so it is fixed too
    assert html.count('<details class="group" id=') == 3
    assert '<h2>Fixed: 1</h2>' in html
    assert '<span class="message">boom<span class="marks">' in html
    assert '<span class="message">why<span class="marks">' in html
    assert '<h2>Unique fails: 1</h2>' in html and '<h2>Unique skips: 1</h2>' in html
    assert f'<span class="name">{SERVERS}.test_b <span class="run">run1</span></span>' in html
    assert '<div class="time">1m 10s</div>' in html
    assert 'id="theme-dark"' in html


def test_errors_grid_report_without_errors():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result("OK", 1.0))
    html = reporter.HTMLErrorsGridReport()(tm)
    assert html.count('<p class="none">None</p>') == 3
    assert "<details" not in html


def test_errors_report_details_line():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result(
        "FAIL", 1.0, trace="Traceback:\n  File x\nDetails: <boom>\nValueError: bad"))
    html = reporter.HTMLErrorsReport()(tm)
    assert "Unique fails: 1" in html and "Unique skips: 0" in html
    assert "&lt;boom&gt;" in html and "ValueError" in html


def test_report_to_file(data_file, tmp_path):
    target = str(tmp_path / "report.html")
    tm = _manager(data_file("tempest.xml"))
    reporter.ReportToFile(reporter.HTMLTrendingReport(), target)(tm)
    with open(target) as f:
        assert "test_create_server" in f.read()


def test_csv_report(data_file, data_dir, tmp_path):
    target = str(tmp_path / "out.csv")
    tm = _manager(data_file("tempest.xml"), required=os.path.join(data_dir, "baseline.list"))
    CSVReporter(tm).generate_to_file(target)
    with open(target) as f:
        rows = list(csv.reader(f))
    assert rows[1][:2] == ["Class", SERVERS]
    rows = [r for r in rows if r[0].isdigit()]
    by_name = {r[1]: r for r in rows}
    assert by_name["test_create_server"][2:4] == ["R", "OK"]
    assert by_name["test_not_run"][2] == "R"
    assert by_name["test_update_port"][2:4] == ["A", "OK"]


def test_csv_report_keeps_raw_messages(data_file, tmp_path):
    target = str(tmp_path / "out.csv")
    tm = _manager(data_file("tempest.xml"))
    reporter.HTMLTrendingReport()(tm)
    CSVReporter(tm).generate_to_file(target, detailed=True)
    with open(target) as f:
        text = f.read()
    assert "<ports>" in text
    assert "&lt;" not in text


def test_trending_report_with_baseline_orders_runs(data_file, data_dir):
    tm = _manager(data_file("tempest.xml"), required=os.path.join(data_dir, "baseline.list"))
    with open(data_file("rally.json")) as source:
        JSONImporter(tm, source).parse()
    html = reporter.HTMLTrendingReport()(tm)
    assert "test_not_run" in html
    assert [e.name for e in tm.get_sorted_executions()][0] == "required"


def test_csv_report_quotes_in_messages(tmp_path):
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_result("run1", TestId(SERVERS, "test_a"),
                  Result("FAIL", 1.0, message='said "no"', trace='file "x"'))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("SKIP", 1.0, message='"why"'))
    target = str(tmp_path / "out.csv")
    CSVReporter(tm).generate_to_file(target, detailed=True)
    with open(target) as f:
        rows = [r for r in csv.reader(f) if r and r[0].isdigit()]
    assert [r[1] for r in rows] == ["test_a", "test_b"]
    assert rows[0][4] == 'said "no"\nfile "x"'
    assert rows[1][4] == '"why"'


@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("detailed", [False, True])
def test_csv_report_header_matches_rows(data_file, data_dir, tmp_path, required, detailed):
    target = str(tmp_path / "out.csv")
    tm = _manager(data_file("tempest.xml"),
                  required=os.path.join(data_dir, "baseline.list") if required else None)
    with open(data_file("rally.json")) as source:
        JSONImporter(tm, source).parse()
    CSVReporter(tm).generate_to_file(target, detailed=detailed)
    with open(target) as f:
        rows = list(csv.reader(f))
    assert {len(r) for r in rows} == {3 + 2 * (2 if detailed else 1)}
    assert rows[0][1] == "class/test name"
    if not required:
        assert rows[0][2] == "Required vs Added"


def test_csv_report_overwrites_file(data_file, tmp_path):
    target = tmp_path / "out.csv"
    target.write_text("old content\n" * 100)
    CSVReporter(_manager(data_file("tempest.xml"))).generate_to_file(str(target))
    assert "old content" not in target.read_text()


INJECTED = '<img src=x onerror="alert(1)">'


def _injected_manager():
    tm = TestsManager()
    run = "/runs/" + INJECTED
    tm.add_execution(run, DATE)
    for name, result in (("test_fail", "FAIL"), ("test_skip", "SKIP")):
        tm.add_result(run, TestId("pkg." + INJECTED, name + INJECTED, options=INJECTED),
                      Result(result, 1.0, message=INJECTED + "\nline2", trace=INJECTED))
    return tm


@pytest.mark.parametrize("report", [reporter.HTMLTrendingReport, reporter.HTMLTrendingGridReport,
                                    reporter.HTMLErrorsReport, reporter.HTMLErrorsGridReport])
def test_reports_escape_every_field(report):
    html = report()(_injected_manager(), detailed=True)
    assert "<img" not in html
    assert "&lt;img src=x onerror=&#34;alert(1)&#34;&gt;" in html


def test_trending_report_keeps_line_breaks_in_messages():
    html = reporter.HTMLTrendingReport()(_injected_manager(), detailed=True)
    assert "&gt;<br />line2" in html


@pytest.mark.parametrize("report", [reporter.HTMLTrendingReport, reporter.HTMLTrendingGridReport])
def test_detailed_failure_hints(report):
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    for name, result in (
        ("failed", Result("FAIL", 1.5, message='expected "a" & <b>\nline two\\nline three')),
        ("error", Result("ERROR", trace="Traceback:\n  File x\nValueError: bad input")),
        ("subunit", Result("FAIL", trace="Traceback: boom\n")),
        ("empty", Result("FAIL")),
        ("skipped", Result("SKIP", message="not available")),
        ("passed", Result("OK", message="output")),
    ):
        tm.add_result("run1", TestId(SERVERS, name), result)

    html = report()(tm, detailed=True)
    assert ('class="status fail" title="expected &#34;a&#34; &amp; &lt;b&gt;\nline two\nline three"'
            '>FAIL<span class="time">1.50s</span>') in html
    assert 'class="status error" title="ValueError: bad input">ERROR' in html
    assert 'class="status fail" title="Traceback: boom">FAIL' in html
    assert 'class="status fail">FAIL' in html
    assert 'class="status skip">SKIP' in html and 'class="status ok">OK' in html
    # The brief report must not start disclosing messages or traces in attributes.
    brief = report()(tm)
    assert "line two" not in brief and "bad input" not in brief


def test_failure_hint_includes_exception_and_details():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    trace = "Traceback:\n  File x\nConflict: already exists\nDetails: <sample>\n"
    result = Result("FAIL", message="Details: <sample>\n", trace=trace)
    tm.add_result("run1", TestId(SERVERS, "test_a"), result)

    html = reporter.HTMLTrendingReport()(tm, detailed=True)
    assert 'title="Conflict: already exists\nDetails: &lt;sample&gt;">FAIL' in html
    assert result.trace == trace and result.message == "Details: <sample>\n"


def test_trending_report_totals():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_execution("run2", DATE)
    for test, result in (("test_a", "OK"), ("test_b", "FAIL"), ("test_c", "SKIP")):
        tm.add_result("run1", TestId(SERVERS, test), Result(result, 1.0))
    tm.add_result("run2", TestId(SERVERS, "test_a"), Result("ERROR", 1.0))
    summaries = tm.summarize()
    run1, run2 = summaries["run1"], summaries["run2"]
    assert (run1.total, run1.ok, run1.fail, run1.skip, run1.na, run1.added) == (3, 1, 1, 1, 0, 3)
    assert (run2.total, run2.error, run2.na, run2.added) == (1, 1, 2, 1)
    html = reporter.HTMLTrendingReport()(tm)
    totals = re.findall(r'<div class="label (\w+)">(\d+)</div>', html)
    assert totals[:7] == [("total", "3"), ("pass", "1"), ("fail", "1"), ("error", "0"),
                          ("skip", "1"), ("na", "0"), ("added", "3")]


def test_trending_report_folds_traces():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_result("run1", TestId(SERVERS, "test_a"),
                  Result("FAIL", 1.0, message="boom", trace="Traceback:\n  File x\nValueError"))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("OK", 1.0))
    html = reporter.HTMLTrendingReport()(tm, detailed=True)
    # the trace keeps its line breaks inside a closed <details> element
    assert ("boom<details><summary>Trace</summary><pre>Traceback:\n  File x\nValueError"
            "</pre></details>") in html
    assert html.count("<details>") == 1
    assert "<details>" not in reporter.HTMLTrendingReport()(tm)


def test_trending_report_numbers_rows_across_classes(data_file):
    html = reporter.HTMLTrendingReport()(_manager(data_file("tempest.xml")))
    numbers = [int(n) for n in re.findall(r'<tr class="test"[^>]*>\s*<td>(\d+)</td>', html)]
    assert numbers == [1, 2, 3, 4]


def _two_runs():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_execution("run2", DATE)
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result("OK", 1.5))
    tm.add_result("run1", TestId(SERVERS, "test_b"),
                  Result("FAIL", 70.0, message="boom", trace="Traceback:\nValueError"))
    tm.add_result("run2", TestId(SERVERS, "test_b"), Result("OK", 2.0))
    tm.add_result("run2", TestId(PORTS, "test_c"), Result("SKIP", None, message="why"))
    return tm


@pytest.mark.parametrize("detailed", [False, True])
def test_grid_cells_are_the_table_cells_as_divs(detailed):
    tm = _two_runs()

    def rows(cells):
        return [(class_name, times, list(class_rows)) for class_name, times, class_rows in
                reporter.HTMLTrendingReport._classes(tm.tests, ["run1", "run2"], detailed, cells)]

    table, grid = rows(reporter.TABLE_CELLS), rows(reporter.GRID_CELLS)
    assert len(grid) == len(table) == 2
    for (name, times, table_rows), (grid_name, grid_times, grid_rows) in zip(table, grid,
                                                                            strict=True):
        assert (grid_name, grid_times) == (name, times)
        for (number, case, cells, flags), grid_row in zip(table_rows, grid_rows, strict=True):
            # str(): Markup.replace would escape the new tags
            divs = str(cells).replace("<td ", '<div role="cell" ').replace("</td>", "</div>")
            assert (grid_row[0], grid_row[1], str(grid_row[2]), grid_row[3]) == \
                (number, case, divs, flags)
            assert "<td" not in grid_row[2]


@pytest.mark.parametrize("detailed", [False, True])
def test_grid_report_layout(detailed):
    html = reporter.HTMLTrendingGridReport()(_two_runs(), detailed=detailed)
    assert "<table" not in html and "<td" not in html
    assert ('class="report detailed"' in html) == detailed
    assert 'style="--runs: 2"' in html
    assert html.count('<section class="class" role="rowgroup">') == 2
    assert html.count('<div class="row" role="row"') == 3
    assert 'data-flags="fc"' in html  # test_b: failed in run 1, then OK
    assert '<div role="cell" class="status ok">OK<span class="time">1.50s</span></div>' in html
    assert ("<details>" in html) == detailed


def test_grid_report_theme_switch():
    html = reporter.HTMLTrendingGridReport()(_two_runs())
    radios = re.findall(
        r'<input type="radio" name="theme" id="theme-(\w+)" value="(\w+)"( checked)?>', html)
    assert radios == [("auto", "auto", " checked"), ("light", "light", ""), ("dark", "dark", "")]
    assert ":root:has(#theme-light:checked) { color-scheme: light; }" in html
    assert ":root:has(#theme-dark:checked) { color-scheme: dark; }" in html


def test_report_to_open_file_streams(data_file):
    tm = _manager(data_file("tempest.xml"))
    target = io.StringIO()
    reporter.ReportToFile(reporter.HTMLTrendingReport(), target)(tm, detailed=True)
    assert target.getvalue() == reporter.HTMLTrendingReport()(tm, detailed=True)


def test_json_summary(data_file, data_dir, tmp_path):
    path = data_file("tempest.xml")
    tm = _manager(path, required=os.path.join(data_dir, "baseline.list"))
    target = tmp_path / "summary.json"
    JSONReporter(tm).generate_to_file(str(target))
    (run,) = json.loads(target.read_text())["runs"]
    assert run["name"] == path and run["file"] == "tempest.xml"
    assert (run["total"], run["ok"], run["fail"], run["error"], run["skip"]) == (4, 2, 1, 0, 1)
    assert run["time"] == 3.5
    # baseline tests the run doesn't have; run tests not in the baseline
    assert (run["na"], run["added"]) == (1, 1)
    assert run["statuses"] == {"FAIL": 1, "OK": 2, "SKIP": 1}
    assert datetime.fromisoformat(run["date"]).tzinfo is not None


def test_failing_results():
    tm = _injected_manager()
    run = next(iter(tm.executions))
    found = failing_results(tm, ["FAIL", "ERROR"])
    assert found == [(run, "pkg." + INJECTED, "test_fail" + INJECTED, "FAIL")]
    assert failing_results(tm, ["ERROR"]) == []


def test_trending_report_row_flags():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_execution("run2", datetime(2026, 1, 2, tzinfo=UTC))
    for test, first, last in (("test_fixed", "FAIL", "OK"), ("test_broken", "OK", "ERROR"),
                              ("test_stable", "OK", "OK"), ("test_always", "FAIL", "FAIL")):
        tm.add_result("run1", TestId(SERVERS, test), Result(first, 1.0))
        tm.add_result("run2", TestId(SERVERS, test), Result(last, 1.0))
    tm.add_result("run1", TestId(SERVERS, "test_gone"), Result("FAIL", 1.0))
    html = reporter.HTMLTrendingReport()(tm)
    by_name = {name: flag for flag, name in re.findall(
        r'<tr class="test" data-flags="(\w*)">.*?<div class="test_name">(\w+)</div>', html,
        re.DOTALL)}
    assert by_name == {"test_always": "fl", "test_broken": "flc", "test_fixed": "fc",
                       # missing from the last run: not failed there
                       "test_gone": "f", "test_stable": ""}
    assert 'id="filter-text"' in html


def test_trending_report_times():
    tm = TestsManager()
    tm.add_execution("run1", DATE)
    tm.add_execution("run2", datetime(2026, 1, 2, tzinfo=UTC))
    tm.add_result("run1", TestId(SERVERS, "test_a"), Result("OK", 1.5))
    tm.add_result("run1", TestId(SERVERS, "test_b"), Result("FAIL", 70.0))
    tm.add_result("run2", TestId(SERVERS, "test_a"), Result("OK", None))
    tm.mark_slowest_test_in_execution_by_name("run1", SERVERS, "test_b", test_options="")
    html = reporter.HTMLTrendingReport()(tm)
    assert '<td class="status ok">OK<span class="time">1.50s</span></td>' in html
    assert '<td class="status fail">FAIL<span class="time slowest">1m 10s</span></td>' in html
    # no time: the status alone
    assert '<td class="status ok">OK</td>' in html
    # class totals per run
    assert re.findall(r'<td class="classtime"><span class="time">([^<]*)</span>', html) == \
        ["1m 12s", "0.00s"]


@pytest.mark.parametrize("report", [reporter.HTMLTrendingReport, reporter.HTMLErrorsReport])
def test_table_layout_for_old_browsers(report, data_file):
    html = report()(_manager(data_file("tempest.xml")), detailed=True)
    # no grid-only CSS or theme switch; the toggle script is gone (groups are <details>)
    for grid_only in ("light-dark(", ":has(", "theme-", "toggleClassByID", "@layer"):
        assert grid_only not in html
    # the grid reports' colours, light and dark
    assert "--fail: #a50000;" in html and "--fail: #c83a3a;" in html
    assert "prefers-color-scheme: dark" in html


def test_grid_layout_shares_colours(data_file):
    html = reporter.HTMLTrendingGridReport()(_manager(data_file("tempest.xml")))
    assert "--fail: light-dark(#a50000, #c83a3a);" in html
    assert '<ul class="legend"' in html
    assert "Old browser? Use <code>--html-layout table</code>" in html
