import json
import re
from datetime import UTC, datetime

from tempest_parser.manager.models import Result
from tempest_parser.manager.names import TestId
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.reports.errors_json import ErrorsJSONReporter
from tempest_parser.reports.known_issues import KnownIssue

from ..conftest import PORTS, SERVERS


def _manager():
    tm = TestsManager()
    tm.add_execution("folder/run1", datetime(2026, 1, 1, tzinfo=UTC))
    tm.add_execution("folder/run2", datetime(2026, 1, 2, tzinfo=UTC))
    tm.add_result("folder/run1", TestId(SERVERS, "test_a", "id-1"), Result("OK", 1.0))
    tm.add_result("folder/run2", TestId(SERVERS, "test_a", "id-1"),
                  Result("FAIL", 1.5, trace="NotFound: Server 10.0.0.1"))
    tm.add_result("folder/run1", TestId(PORTS, "test_b"), Result("ERROR", 2.0, "setup broke"))
    tm.add_result("folder/run2", TestId(PORTS, "test_b"), Result("OK", 1.0))
    tm.add_result("folder/run2", TestId(PORTS, "test_c"), Result("SKIP", 0.0, "why"))
    return tm


def test_structure(tmp_path):
    issue = KnownIssue(re.compile("NotFound"), "https://bugs.example.com/1", 3)
    path = tmp_path / "errors.json"
    ErrorsJSONReporter(_manager(), (issue,)).generate_to_file(str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert list(data) == ["runs", "top3", "groups"]
    assert data["runs"] == [
        {"name": "folder/run1", "file": "run1", "date": "2026-01-01T00:00:00+00:00",
         "ok": 1, "fail": 0, "error": 1, "skip": 0},
        {"name": "folder/run2", "file": "run2", "date": "2026-01-02T00:00:00+00:00",
         "ok": 1, "fail": 1, "error": 0, "skip": 1},
    ]
    assert data["top3"] == {"covered": 2, "total": 2}
    fail, error, skip, fixed = data["groups"]
    assert fail == {
        "kind": "fail", "key": "NotFound: Server <ip>", "example": "NotFound: Server 10.0.0.1",
        "anchor": fail["anchor"], "exception": "NotFound", "service": "compute",
        "runs": ["run2"], "known": True,
        "issue": {"pattern": "NotFound", "link": "https://bugs.example.com/1", "line": 3},
        "tests": [{"class": SERVERS, "name": "test_a", "options": "", "uuid": "id-1",
                   "run": "run2", "status": "FAIL", "mark": "new",
                   "message": "NotFound: Server 10.0.0.1", "time": 1.5,
                   "rerun": fail["tests"][0]["rerun"]}],
    }
    assert fail["anchor"].startswith("fail-")
    assert re.search(fail["tests"][0]["rerun"], f"{SERVERS}.test_a[id-1,smoke]")
    # an error without a known issue; skips and fixed failures aren't matched
    assert (error["kind"], error["known"], error["issue"]) == ("error", False, None)
    assert (skip["kind"], skip["known"], skip["tests"][0]["mark"]) == ("skip", None, "")
    assert (fixed["kind"], fixed["known"], fixed["key"], fixed["tests"][0]["mark"]) == \
        ("fixed", None, "setup broke", "fixed")


def test_without_known_issues():
    data = ErrorsJSONReporter(_manager()).summary()
    assert [group["known"] for group in data["groups"]] == [None] * 4
