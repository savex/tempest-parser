import logging
import os
import warnings
from collections.abc import Iterable, KeysView
from dataclasses import dataclass, field
from datetime import datetime

from tempest_parser.const import REQUIRED_RUN, Status
from tempest_parser.manager.models import Case, Execution, Result, Summary, file_date
from tempest_parser.manager.names import TestId, parse_test_id
from tempest_parser.resources import resource_path

log = logging.getLogger(__name__)



@dataclass(slots=True)
class _ClassIndex:
    """Lookup tables for one class's tests (see TestsManager._class_index)."""
    tests: list[Case]
    length: int = 0
    # (test name, options) -> positions in `tests`
    by_key: dict[tuple[str, str], list[int]] = field(default_factory=dict)
    # test name -> first position
    by_name: dict[str, int] = field(default_factory=dict)


# (class, test name, uuid, options, tags)
SplitName = tuple[str, str, str, str, list[str]]


def _legacy_id(class_name: str, test_name: str, uuid: str, options: str,
               tags: Iterable[str] | None = None) -> TestId:
    """The TestId of the old add_*_for_test arguments: a class fixture was passed as
    class "setUpClass" or "tearDownClass" and the class as the test name."""
    if class_name in ("setUpClass", "tearDownClass"):
        return TestId(test_name, setup=class_name)
    return TestId(class_name, test_name, uuid, options, tuple(tags or ()))


class TestsManager:
    """All runs and their results, matched by class, test name, options and UUID.

    `tests`: class name -> [Case]; `executions`: run name -> Execution.
    """

    def __init__(self) -> None:
        self.tests: dict[str, list[Case]] = {}
        self.executions: dict[str, Execution] = {}
        self.required_execution_name = REQUIRED_RUN
        # class name -> lookup tables; see _class_index
        self._index: dict[str, _ClassIndex] = {}

    def add_required(self, all_tests_filepath: str, use_raw_names: bool = False) -> None:
        """Preload the baseline test list (relative paths are under the package) as the
        `required` run. Replaces the tests loaded so far."""
        path = all_tests_filepath if os.path.isabs(all_tests_filepath) \
            else resource_path("res", all_tests_filepath)
        self.tests = self._all_tests_file_preload(path, use_raw_names=use_raw_names)
        self.add_execution(REQUIRED_RUN, file_date(path))

    # In case we'll need to list all of the tests in tempest
    # and mark which ones was executed, we have list of all tests
    # It produced by ./tempest run --list-tests >all_tests_tag_<N>.list
    def _all_tests_file_preload(self, resource_file: str,
                                use_raw_names: bool = False) -> dict[str, list[Case]]:
        _tests: dict[str, list[Case]] = {}

        with open(resource_file, encoding="utf-8") as tests_file:
            for line in tests_file:
                if not line.strip():
                    continue
                test_id = parse_test_id(line.strip(), raw=use_raw_names)
                if test_id is None or test_id.setup:
                    # kept as before: an unknown id is an empty test of an unnamed class
                    class_name = test_id.cls if test_id else ""
                    case = Case("")
                else:
                    class_name = test_id.cls
                    case = Case(test_id.name, test_id.uuid, test_id.options, list(test_id.tags))
                case.results[REQUIRED_RUN] = Result(Status.REQUIRED, 0.0)
                _tests.setdefault(class_name, []).append(case)
        return _tests

    @staticmethod
    def split_test_name(full_test_name: str, raw_names: bool = False) -> SplitName:
        """(class, test name, uuid, options, tags) of a test id; empty parts when it isn't one.

        Deprecated since 3.1.0, removed in 4.0.0: use
        `tempest_parser.manager.names.parse_test_id`, which returns a `TestId`.
        """
        warnings.warn("TestsManager.split_test_name is deprecated and goes in 4.0.0; use "
                      "tempest_parser.manager.names.parse_test_id", DeprecationWarning,
                      stacklevel=2)
        test_id = parse_test_id(full_test_name, raw=raw_names)
        if test_id is None:
            return "", "", "", "", []
        if test_id.setup:
            return test_id.cls, "", "", "", []
        return test_id.cls, test_id.name, test_id.uuid, test_id.options, list(test_id.tags)

    def _class_index(self, class_name: str) -> _ClassIndex | None:
        """Lookup indexes for one class's tests, or None if the class is unknown.

        Kept up to date by _append_test; rebuilt when the class's list was replaced or
        changed elsewhere (add_required, code that edits `tests` directly).
        """
        tests = self.tests.get(class_name)
        if tests is None:
            return None
        cached = self._index.get(class_name)
        if cached is None or cached.tests is not tests or cached.length != len(tests):
            cached = _ClassIndex(tests, len(tests))
            for position, test in enumerate(tests):
                cached.by_key.setdefault((test.test_name, test.test_options), []).append(position)
                cached.by_name.setdefault(test.test_name, position)
            self._index[class_name] = cached
        return cached

    def _append_test(self, class_name: str, test_item: Case) -> None:
        tests = self.tests.setdefault(class_name, [])
        cached = self._class_index(class_name)
        assert cached is not None
        position = len(tests)
        tests.append(test_item)
        cached.length += 1
        cached.by_key.setdefault((test_item.test_name, test_item.test_options),
                                 []).append(position)
        cached.by_name.setdefault(test_item.test_name, position)

    def test_name_lookup(self, class_name: str, test_name: str, uuid: str | None,
                         test_options: str | None) -> int:
        """Position of the first test with this name and options whose UUID matches
        (either UUID empty counts as a match), or -1."""
        cached = self._class_index(class_name)
        # options None match no test: every test has them as a string
        if cached is None or test_options is None:
            return -1
        tests = cached.tests
        for position in cached.by_key.get((test_name, test_options), ()):
            _uuid = tests[position].uuid
            if uuid == '' or _uuid == '' or _uuid == uuid:
                return position
        return -1

    def test_name_lookup_bare(self, class_name: str, test_name: str) -> int:
        cached = self._class_index(class_name)
        if cached is None:
            return -1
        return cached.by_name.get(test_name, -1)

    def partial_class_name_lookup(self, class_name_short: str, test_name: str,
                                  uuid: str | None = None,
                                  test_options: str | None = None) -> str | None:
        _list = []
        for _class_name in self.tests:
            if _class_name.endswith(class_name_short):
                _index = self.test_name_lookup(_class_name, test_name,
                                               uuid, test_options)
                if _index > -1:
                    _full_class_name = _class_name
                    _list.append(_full_class_name)
        return _list[0] if _list else None

    def add_execution(self, name: str, date: datetime) -> None:
        """Record a run; `date` is a UTC datetime. A run of the same name is replaced."""
        self.executions[name] = Execution(name, date)

    def get_sorted_executions(self) -> list[Execution]:
        """Runs ordered by date; runs with the same date keep the order they were added in."""
        return sorted(self.executions.values(), key=lambda execution: execution.date)

    def mark_slowest_test_in_execution_by_name(self, execution_name: str, class_name: str,
                                               test_name: str, uuid: str | None = None,
                                               test_options: str | None = None) -> None:
        _index = self.test_name_lookup(class_name, test_name, uuid,
                                       test_options)
        if _index > -1:
            # mark slowest tests
            self.tests[class_name][_index].results[execution_name].slowest = True
        else:
            log.warning("Parsed slowest test not found in list: %s, %s, %s",
                        execution_name, class_name, test_name)

    def _find(self, test_id: TestId, short: bool = False, bare: bool = False) -> tuple[str, int]:
        """(full class name, position or -1) of a test.

        `short`: the class name may be the end of a longer one; the first class that ends with
        it and has the test is used. `bare`: match the test name only, not the options or uuid.
        """
        def position(class_name: str) -> int:
            if bare:
                return self.test_name_lookup_bare(class_name, test_id.name)
            return self.test_name_lookup(class_name, test_id.name, test_id.uuid,
                                         test_id.options)

        class_name = test_id.cls
        if short:
            class_name = next((name for name in self.tests
                               if name.endswith(class_name) and position(name) > -1),
                              class_name)
        return class_name, position(class_name)

    def _add_setup_result(self, run: str, class_name: str, result: Result) -> None:
        """A class setup or teardown failure: kept on the first test of the class, if any."""
        tests = self.tests.get(class_name)
        if tests:
            result.setup_fail = True
            tests[0].results[run] = result

    def add_result(self, run: str, test_id: TestId, result: Result, short: bool = False,
                   bare: bool = False) -> None:
        """Add or replace a test's result in a run; a test not seen yet is added.

        A second result for the same test and run keeps both messages, the old one first.
        A class fixture id (`test_id.setup`) goes to the first test of the class.
        `short` and `bare` are as in `_find`.
        """
        if test_id.setup:
            self._add_setup_result(run, test_id.cls, result)
            return
        class_name, position = self._find(test_id, short, bare)
        if position < 0:
            case = Case(test_id.name, test_id.uuid, test_id.options, list(test_id.tags))
            case.results[run] = result
            self._append_test(class_name, case)
            return
        results = self.tests[class_name][position].results
        old = results.get(run)
        if old is not None:
            result.message = f"{old.result}: {old.message}\n\n{result.result}: {result.message}\n"
        results[run] = result

    def add_fail_data(self, run: str, test_id: TestId, message: str, trace: str,
                      short: bool = False) -> None:
        """Set the message and trace of a test's result in a run (the first test of the class
        for a class fixture id); logs a warning when the test isn't there."""
        if test_id.setup:
            tests = self.tests.get(test_id.cls)
            if not tests:
                return
            result = tests[0].results[run]
        else:
            class_name, position = self._find(test_id, short)
            if position < 0:
                log.warning("Test not found: %s, %s; for message: %s",
                            class_name, test_id.name, message)
                return
            result = self.tests[class_name][position].results[run]
        result.trace = trace
        result.message = message

    def add_fail_data_for_test(self, execution_name: str, class_name: str, test_name: str,
                               test_options: str, trace: str, message: str,
                               class_name_short: bool = False,
                               uuid: str | None = None) -> None:
        """Deprecated since 3.1.0, removed in 4.0.0: use `add_fail_data`."""
        warnings.warn("TestsManager.add_fail_data_for_test is deprecated and goes in 4.0.0; "
                      "use add_fail_data", DeprecationWarning, stacklevel=2)
        self.add_fail_data(execution_name,
                           _legacy_id(class_name, test_name, uuid or "", test_options),
                           message, trace, short=class_name_short)

    def add_result_for_test(self, execution_name: str, class_name: str, test_name: str,
                            uuid: str, test_options: str, result: str,
                            running_time: float | None, message: str = '', trace: str = '',
                            tags: Iterable[str] | None = None, class_name_short: bool = False,
                            test_name_bare: bool = False) -> None:
        """Deprecated since 3.1.0, removed in 4.0.0: use `add_result`."""
        warnings.warn("TestsManager.add_result_for_test is deprecated and goes in 4.0.0; "
                      "use add_result", DeprecationWarning, stacklevel=2)
        self.add_result(execution_name,
                        _legacy_id(class_name, test_name, uuid, test_options, tags),
                        Result(result, running_time, message, trace),
                        short=class_name_short, bare=test_name_bare)

    def get_tests_for_class(self, class_name: str) -> list[Case]:
        return self.tests.get(class_name, [])

    def get_executions(self) -> KeysView[str]:
        return self.executions.keys()

    def get_test_classes(self) -> KeysView[str]:
        return self.tests.keys()

    def class_has_errors(self, class_name: str) -> bool:
        """True if any test of the class failed in any run."""
        return any(result.result == Status.FAIL
                   for test in self.tests.get(class_name, ())
                   for result in test.results.values())

    def summarize(self, executions: Iterable[str] | None = None) -> dict[str, Summary]:
        """{run name: Summary} for the given runs (all by default), in one pass over the tests.

        Statuses are matched without regard to case. `na` counts the tests that have no result
        in the run, `added` the run's tests that have none in the baseline list."""
        names = list(self.executions) if executions is None else list(executions)
        summaries = {name: Summary() for name in names}
        for tests in self.tests.values():
            for test in tests:
                added = REQUIRED_RUN not in test.results
                for name, summary in summaries.items():
                    result = test.results.get(name)
                    if result is None:
                        summary.na += 1
                        continue
                    summary.total += 1
                    summary.added += added
                    if result.time:
                        summary.time += result.time
                    status = result.result.upper()
                    if status == Status.OK:
                        summary.ok += 1
                    elif status == Status.FAIL:
                        summary.fail += 1
                    elif status == Status.ERROR:
                        summary.error += 1
                    elif status == Status.SKIP:
                        summary.skip += 1
        return summaries

    def get_summary_for_execution(self, execution_name: str) -> Summary:
        return self.summarize([execution_name])[execution_name]

    def log_summaries(self, executions: Iterable[str]) -> None:
        """Log a one-line summary of each of the given runs."""
        for name, summary in self.summarize(executions).items():
            log.info("Tempest testrun %s: %s executed: %s passed, %s failed, %s skipped",
                     name, summary.total, summary.ok, summary.fail, summary.skip)
