import dataclasses
from collections.abc import Iterable, Iterator
from typing import IO, Any

import jinja2
from markupsafe import Markup, escape

from tempest_parser.const import REQUIRED_RUN, Column, Status
from tempest_parser.manager.models import Case, Result, format_seconds
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports.errors import (
    NO_MESSAGE,
    VIEWS,
    ErrorGroup,
    ErrorGroups,
    categorize,
    error_groups,
    split_message,
    top_share,
)
from tempest_parser.reports.known_issues import KnownIssue
from tempest_parser.resources import PACKAGE

# a template's variables
Data = dict[str, Any]



def line_breaks(text: str) -> Markup:
    # escape the text, then turn python linebreaks into html breaks
    return Markup("<br />").join(escape(text).split("\n"))


_FAILED = {Status.FAIL, Status.ERROR}


def _failure_hint(result: Result) -> str:
    """Show the errors report's main message and any separate details on hover."""
    message, details, _ = split_message(result)
    if message == NO_MESSAGE:
        # A subunit traceback can be just one line, e.g. "Traceback: boom".
        message = (result.message or result.trace).rstrip().rpartition("\n")[2]
    if details and not message.startswith("Details:"):
        message += f"\nDetails: {details}"
    return message.replace(r"\n", "\n").strip()


def _class_times(cases: list[Case], runs: list[str]) -> list[str]:
    """Each run's total time of the class's tests, formatted; "" where none of them ran."""
    totals: dict[str, float | None] = dict.fromkeys(runs)
    for case in cases:
        for run in runs:
            result = case.results.get(run)
            if result is not None:
                totals[run] = (totals[run] or 0.0) + (result.time or 0.0)
    return [format_seconds(totals[run]) for run in runs]


@dataclasses.dataclass(frozen=True, slots=True)
class _Cells:
    """Builds a row's result cells as plain strings from escaped values; the row joins them
    into one Markup. Much faster than rendering each cell through the template or
    Markup.format(). `start` opens a cell, `end` closes it: <td> for the table report,
    <div role="cell"> for the grid one."""
    start: str
    end: str

    def cell(self, css: str, content: str = "", title: str = "") -> str:
        hint = f' title="{escape(title)}"' if title else ""
        return f'<{self.start} class="{css}"{hint}>{content}</{self.end}>'

    def required(self, result: Result | None) -> str:
        if result is None:
            return self.cell("status added", "A")
        return self.cell("status required", escape(result.result))

    def status(self, result: Result, detailed: bool) -> str:
        """Status, then the time on a line of its own (bold for the run's slowest tests)."""
        time = format_seconds(result.time)
        if time:
            css = "time slowest" if result.slowest else "time"
            time = f'<span class="{css}">{time}</span>'
        status = result.result
        hint = _failure_hint(result) if detailed and status in _FAILED else ""
        return self.cell(f"status {escape(status.lower())}", f"{escape(status)}{time}", hint)

    def notes(self, result: Result) -> str:
        """Message, then the trace folded in a <details> element."""
        message = "<br />".join(escape(result.message).split("\n"))
        if result.trace:
            message += (f"<details><summary>Trace</summary>"
                        f"<pre>{escape(result.trace)}</pre></details>")
        return self.cell("tracemessage", message)


TABLE_CELLS = _Cells("td", "td")
GRID_CELLS = _Cells('div role="cell"', "div")


class _HTMLReport:
    """An HTML report rendered from a Jinja2 template; subclasses name it in `tmpl` and add
    their template variables in `_extend_data`."""
    tmpl: str

    def __init__(self) -> None:
        # autoescape: every value from the results is escaped when rendered
        self.jinja2_env = jinja2.Environment(
            loader=jinja2.PackageLoader(PACKAGE, 'templates'),
            autoescape=True,
            trim_blocks=True,
            lstrip_blocks=True)
        self.jinja2_env.filters['linebreaks'] = line_breaks

    def __call__(self, tests_manager: TestsManager, detailed: bool = False) -> str:
        """The report for a TestsManager's results as a string; the results are only read."""
        return "".join(self.generate(tests_manager, detailed))

    def generate(self, tests_manager: TestsManager, detailed: bool = False) -> Iterator[str]:
        """The report as an iterator of text pieces, so it can be written as it is rendered."""
        data = self.common_data()
        data.update({
            "executions": tests_manager.get_sorted_executions(),
            "detailed": detailed,
            "tests": tests_manager.tests,
        })
        data["summaries"] = tests_manager.summarize(
            [execution.name for execution in data["executions"]])
        self._extend_data(data, tests_manager)

        tmpl = self.jinja2_env.get_template(self.tmpl)
        return tmpl.generate(data)

    def common_data(self) -> Data:
        return {
            'report': self,
            'Column': Column,
            'REQUIRED_RUN': REQUIRED_RUN,
            'format_seconds': format_seconds,
        }

    def _extend_data(self, data: Data, tests_manager: TestsManager) -> None:
        # extra data for a report's template
        pass


# (class name, each run's class time, rows); a row is (number, test, cells, flags)
Row = tuple[int, Case, Markup, str]
ClassRows = tuple[str, list[str], Iterator[Row]]


class HTMLTrendingReport(_HTMLReport):
    """Runs as columns of an HTML table."""
    tmpl = "tempest_trending_report.html"
    cells = TABLE_CELLS

    def _extend_data(self, data: Data, tests_manager: TestsManager) -> None:
        data['runs'] = [e for e in data['executions'] if e.name != REQUIRED_RUN]
        data['classes'] = self._classes(data['tests'], [e.name for e in data['runs']],
                                        data['detailed'], self.cells)

    @staticmethod
    def _classes(tests: dict[str, list[Case]], runs: list[str], detailed: bool,
                 cells_of: _Cells = TABLE_CELLS) -> Iterator[ClassRows]:
        """(class name, rows) for each class, sorted; rows are made as the template reads
        them. Each row's result cells are escaped here into one Markup string, which keeps
        the per-cell work out of the template.

        A row is (number, test, cells, flags); flags are the letters the report's filters
        look for: "f" failed (FAIL or ERROR) in some run, "l" failed in the last run (runs are
        ordered by date), "c" the status differs between the runs the test ran in."""
        blank = cells_of.cell("status blank")
        if detailed:
            blank += blank
        number = 0

        def rows(cases: Iterable[Case]) -> Iterator[Row]:
            nonlocal number
            for case in sorted(cases, key=lambda c: c.test_name):
                number += 1
                cells = [cells_of.required(case.results.get(REQUIRED_RUN))]
                statuses: set[str] = set()
                result: Result | None = None
                for run in runs:
                    result = case.results.get(run)
                    if result is None:
                        cells.append(blank)
                        continue
                    statuses.add(result.result)
                    cells.append(cells_of.status(result, detailed))
                    if detailed:
                        cells.append(cells_of.notes(result))
                flags = ("f" if statuses & _FAILED else "") + \
                    ("l" if result is not None and result.result in _FAILED else "") + \
                    ("c" if len(statuses) > 1 else "")
                yield number, case, Markup("".join(cells)), flags

        for class_name in sorted(tests):
            yield class_name, _class_times(tests[class_name], runs), rows(tests[class_name])


class HTMLTrendingGridReport(HTMLTrendingReport):
    """The trending report laid out with CSS grid: every row is a subgrid of one grid, so
    the header and the first columns stay in view while scrolling."""
    tmpl = "tempest_trending_grid.html"
    cells = GRID_CELLS


class HTMLErrorsReport(_HTMLReport):
    """Failures, errors and skips grouped by message (reports/errors.py). With several runs, the
    last run's failures are marked new or recurring and a section lists the fixed ones; with
    known issues, fail and error groups are marked known (with the issue's link) or unknown."""
    tmpl = "tempest_errors_report.html"

    def __init__(self, known_issues: tuple[KnownIssue, ...] | None = None,
                 view: str = "message") -> None:
        super().__init__()
        # None: no known issues file, so no known / unknown marks
        self.known_issues = known_issues
        if view not in VIEWS:
            raise ValueError(f"Unknown view: {view}")
        # the groups as they are ("message"), or under their exception type or service
        self.view = view

    def _extend_data(self, data: Data, tests_manager: TestsManager) -> None:
        runs = [run.name for run in data["executions"] if run.name != REQUIRED_RUN]
        groups = error_groups(tests_manager, runs, self.known_issues)
        data["several_runs"] = len(runs) > 1
        data["known_issues"] = self.known_issues is not None
        data["runs"] = [run for run in data["executions"] if run.name != REQUIRED_RUN]
        data["fails"] = groups.fails
        data["errors"] = groups.errors
        data["skips"] = groups.skips
        data["fixed"] = groups.fixed
        data["top_covered"], data["top_total"] = top_share(groups)
        data["view"] = self.view
        data["views"] = views = self._views(groups)
        # the same, as anchors, for the grid layout's view switch
        data["view_anchors"] = {
            css: {view: [(name, [group.anchor for group in members]) for name, members in by_view]
                  for view, by_view in section.items()}
            for css, section in views.items()}

    @staticmethod
    def _views(groups: ErrorGroups) -> dict[str, dict[str, list[tuple[str, list[ErrorGroup]]]]]:
        """{section: {view: [(category, groups)]}} of the exception and service views."""
        sections = {"fail": groups.fails, "error": groups.errors, "skip": groups.skips,
                    "fixed": groups.fixed}
        return {css: {view: categorize(section.values(), view)
                      for view in VIEWS[1:]}
                for css, section in sections.items()}


class HTMLErrorsGridReport(HTMLErrorsReport):
    """The errors report laid out with CSS grid: each message is a <details> group that opens
    to its tests, with a filter and the grid reports' theme switch."""
    tmpl = "tempest_errors_grid.html"


class ReportToFile:
    def __init__(self, report: _HTMLReport, target: str | IO[str]) -> None:
        self.report = report
        self.target = target

    def __call__(self, tests_manager: TestsManager, detailed: bool = False) -> None:
        """Write the report to a path or an open file as it is rendered."""
        pieces = self.report.generate(tests_manager, detailed)
        if isinstance(self.target, str):
            with open(self.target, "w", encoding="utf-8") as target:
                target.writelines(pieces)
        else:
            self.target.writelines(pieces)
