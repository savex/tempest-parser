"""The errors report's groups as JSON, for bug trackers and CI dashboards (`--errors-json`)."""
import json
from typing import Any

from tempest_parser.const import REQUIRED_RUN
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports.errors import ErrorGroup, ErrorGroups, error_groups, top_share
from tempest_parser.reports.known_issues import KnownIssue

# JSON kind of each section
_KINDS = (("fail", "fails"), ("error", "errors"), ("skip", "skips"), ("fixed", "fixed"))


class ErrorsJSONReporter:
    """The runs' counts, the share of failures in the three largest groups, and every group:

        {"runs": [{"name": "run_4.log", "file": "run_4.log", "date": "2026-11-23T22:08:00+00:00",
                   "ok": 29, "fail": 2, "error": 0, "skip": 1}],
         "top3": {"covered": 2, "total": 2},
         "groups": [{"kind": "fail", "key": "NotFound: Server <uuid>",
                     "example": "NotFound: Server 0b3c...", "anchor": "fail-1a2b3c4d",
                     "exception": "NotFound", "service": "compute", "runs": ["run_4.log"],
                     "known": true, "issue": {"pattern": "NotFound", "link": "...", "line": 1},
                     "tests": [{"class": "...", "name": "test_a", "options": "", "uuid": "id-1",
                                "run": "run_4.log", "status": "FAIL", "mark": "new",
                                "message": "...", "time": 1.5, "rerun": "^...$"}]}]}

    `known` is true or false for fail and error groups when known issues are given, else null;
    `issue` is the matching known issue or null. `mark` is "new", "recurring", "fixed" or "".
    """

    def __init__(self, test_manager: TestsManager,
                 known_issues: tuple[KnownIssue, ...] | None = None) -> None:
        self.test_manager = test_manager
        self.known_issues = known_issues

    def summary(self) -> dict[str, Any]:
        tm = self.test_manager
        executions = [run for run in tm.get_sorted_executions() if run.name != REQUIRED_RUN]
        names = [run.name for run in executions]
        groups = error_groups(tm, names, self.known_issues)
        summaries = tm.summarize(names)
        covered, total = top_share(groups)
        return {
            "runs": [{
                "name": run.name,
                "file": run.filename,
                "date": run.date.isoformat(timespec="seconds"),
                "ok": summaries[run.name].ok,
                "fail": summaries[run.name].fail,
                "error": summaries[run.name].error,
                "skip": summaries[run.name].skip,
            } for run in executions],
            "top3": {"covered": covered, "total": total},
            "groups": self._groups(groups),
        }

    def _groups(self, groups: ErrorGroups) -> list[dict[str, Any]]:
        found = []
        for kind, section in _KINDS:
            for group in getattr(groups, section).values():
                found.append(self._group(kind, group))
        return found

    def _group(self, kind: str, group: ErrorGroup) -> dict[str, Any]:
        matched = self.known_issues is not None and kind in ("fail", "error")
        issue = group.known
        return {
            "kind": kind,
            "key": group.key,
            "example": group.example,
            "anchor": group.anchor,
            "exception": group.exception,
            "service": group.service,
            "runs": group.runs,
            "known": (issue is not None) if matched else None,
            "issue": None if issue is None else {
                "pattern": issue.pattern.pattern, "link": issue.link, "line": issue.line},
            "tests": [{
                "class": entry.test_class,
                "name": entry.test_name,
                "options": entry.test_options,
                "uuid": entry.uuid,
                "run": entry.run_file,
                "status": entry.result.result,
                "mark": entry.mark,
                "message": entry.message,
                "time": entry.time,
                "rerun": entry.rerun_pattern,
            } for entry in group.tests],
        }

    def generate_to_file(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as target:
            json.dump(self.summary(), target, indent=2, ensure_ascii=False)
            target.write("\n")
