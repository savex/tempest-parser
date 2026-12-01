import csv
import json
import logging
import re
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime
from typing import IO, Any
from xml.etree.ElementTree import Element, parse

from subunit import make_stream_binary
from subunit.filters import run_tests_from_stream
from subunit.test_results import TestByTestResult
from testtools import StreamToExtendedDecorator

from tempest_parser.const import REQUIRED_RUN, Status
from tempest_parser.manager.models import Result, file_date, parse_seconds
from tempest_parser.manager.names import TestId, parse_test_id
from tempest_parser.manager.options import XML_TIME_UNITS, ImportOptions, legacy_options
from tempest_parser.manager.test_manager import TestsManager

log = logging.getLogger(__name__)

CSV_OWN = 1
CSV_XUNIT = 2


# C0 and C1 control characters, DEL included
_CONTROL_CHARS = ''.join(map(chr, [*range(0, 32), *range(127, 160)]))
_CONTROL_CHARS_RE = re.compile(f'[{re.escape(_CONTROL_CHARS)}]')


def remove_control_chars(s: str) -> str:
    return _CONTROL_CHARS_RE.sub('', s)


def k8s_slow_extract(_reason: str) -> tuple[str, str]:
    """(message, trace) of a k8s failure: the Go error strings and "not to have occurred"
    lines as the message, or the whole text as the trace when there are none."""
    _tmp: list[str] = []
    _m = ""
    _t = ""
    _lines = _reason.splitlines()
    for idx in range(len(_lines)-1):
        _line = _lines[idx].strip()
        _next_line = _lines[idx+1].strip()
        if _line.startswith("<*errors.errorString") and \
                _next_line.startswith("s: \""):
            raw = _next_line.split('"')[1].encode('ascii', 'ignore')
            if raw.count(b"\\x00") > 1:
                raw = raw.replace(b"\\x00", b"")
            _tmp.append(remove_control_chars(raw.decode('utf-8')))
        elif _next_line.startswith("not to have occurred"):
            _tmp.append(_line.encode('ascii', 'ignore').decode('ascii'))
    if len(_tmp) > 0:
        _m = "\n".join(_tmp)
    else:
        _t = _reason
    return _m, _t


class ImporterBase:
    """Imports one file or stream into a TestsManager; `options` say how (see ImportOptions).

    The keyword arguments taken before 3.1.0 (`status_filters`, `run_name`, `run_date`,
    `force_single_execution`, `use_raw_names`, `time_unit`) still work with a
    DeprecationWarning; they go in 4.0.0.
    """

    def __init__(self, test_manager: TestsManager, source: IO[Any],
                 options: ImportOptions | None = None, **legacy: Any) -> None:
        self.source = source
        self.tm = test_manager
        self.options = legacy_options(type(self).__name__, options, legacy)

    def execution_name(self, default: str) -> str:
        return self.options.run_name or default

    def execution_date(self) -> datetime:
        return self.options.run_date or file_date(self.source)

    def add_execution(self, name: str, date: datetime) -> None:
        self.tm.add_execution(name, date)


# Example of pytest4 xml structure
"""<?xml version="1.0" encoding="UTF-8"?>
<testsuites disabled="" errors="" failures="" name="" tests="" time="">
    <testsuite disabled="" errors="" failures="" hostname="" id=""
               name="" package="" skipped="" tests="" time="" timestamp="">
        <properties>
            <property name="" value=""/>
        </properties>
        <testcase assertions="" classname="" name="" status="" time="">
            <skipped/>
            <error message="" type=""/>
            <failure message="" type=""/>
            <system-out/>
            <system-err/>
        </testcase>
        <system-out/>
        <system-err/>
    </testsuite>
</testsuites>
"""


# jUnit XML elements of a testcase that set its status; others (properties, ...) are ignored
_XML_STATUS_TAGS = {"skipped", "failure", "error", "system-err"}

# a k8s (klog) log line: "I0102 03:04:05.678: ..."
_K8S_LOG_LINE_RE = re.compile(
    r"^.{0,3}\s+\d{1,2}\s\d{1,2}:\d{1,2}:\d{1,2}\.\d{0,3}:.*$", re.MULTILINE)
# a k8s error: everything between "<digit>\n" and "\n/go"
_K8S_ERRORS_RE = re.compile(r"(?s)(?<=\d\n)(.*?)(?=\n\/go)", re.MULTILINE)
_PYTEST_ERROR_RE = re.compile(r"^E\s+.*$", re.MULTILINE)
_PYTEST_MESSAGE_RE = re.compile(r"^[a-z,A-Z]+\:\s.*$", re.MULTILINE)


class XMLImporter(ImporterBase):
    # time attributes are seconds in jUnit XML, but some tools write whole milliseconds
    time_scale = 1.0


    @staticmethod
    def _detect_time_scale(root: Element) -> float:
        """1.0 (seconds) when any testcase time has a decimal point, else 1000.0: a file
        of whole numbers only is read as milliseconds."""
        times = [tc.get('time', '') for tc in root.iter('testcase')]
        if any('.' in t for t in times) or not any(t.strip() for t in times):
            return 1.0
        return 1000.0

    def _parse_duration(self, duration: str) -> float | None:
        seconds = parse_seconds(duration)
        return None if seconds is None else seconds / self.time_scale

    @staticmethod
    def _parse_status(status: list[Element]) -> tuple[str, str, str]:
        # XML has one child node for status and text as a reason
        if not len(status):
            return Status.OK, "Test passed", ""
        else:
            _status = ""
            _reason = ""
            _sysout = ""
            _idx = 0
            # cut system-out
            while len(status) > 0 and _idx < len(status):
                if status[_idx].tag == 'system-out':
                    _status = Status.OK
                    _sysout = f"{status[_idx].tag}:\n{status[_idx].text}"
                    _ = status.pop(_idx)
                else:
                    _idx += 1

            # iterate others
            while len(status) > 0:
                # last encountered node will be the status
                _s = status.pop()
                if _s.tag not in _XML_STATUS_TAGS:
                    continue
                _status = Status.parse(_s.tag)
                _reason = f"{_s.tag}:\n{_s.text}\n{_reason}"
            return _status or Status.OK, _reason, _sysout

    def _test_id(self, node: Element) -> TestId:
        """The test id of a testcase element; with raw names the name is kept whole."""
        class_name = node.attrib["classname"]
        # drop a '%' and the character after it
        percent = class_name.find("%")
        if percent > 0:
            class_name = class_name[:percent] + class_name[percent + 2:]
        name = node.attrib["name"]
        if self.options.raw_names:
            return TestId(class_name, name)
        test_id = parse_test_id(f"{class_name}.{name}") or TestId("")
        # the class is the one in the file, even when the id doesn't parse
        return TestId(class_name, test_id.name, test_id.uuid, test_id.options, test_id.tags)

    def _add_testcase(self, run: str, node: Element) -> None:
        status, reason, _sysout = self._parse_status(list(node))
        if status in self.options.status_filters:
            return
        message, trace = "", ""
        if status == Status.SKIP:
            message = reason
        elif status == Status.FAIL:
            message, trace = self._failure(reason)
        time = self._parse_duration(node.attrib.get("time", "0"))
        self.tm.add_result(run, self._test_id(node), Result(status, time, message, trace))

    def parse(self) -> None:
        root = parse(self.source).getroot()
        date = self.execution_date()
        unit = self.options.xml_time_unit
        self.time_scale = (self._detect_time_scale(root) if unit is None
                           else XML_TIME_UNITS[unit])
        # one testsuite, or several under testsuites
        suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
        for suite in suites:
            run = self.execution_name(self.options.force_single or self.source.name)
            for node in suite.findall("testcase"):
                self._add_testcase(run, node)
            self.add_execution(run, date)

    # failures: (message, trace) of a failed testcase's text

    @classmethod
    def _failure(cls, reason: str) -> tuple[str, str]:
        """(message, trace) of a failure's text: the last real traceback when there are
        several, the error lines of a k8s or pytest failure, or else the whole text as the
        trace."""
        if reason.count("Traceback") > 1:
            return "", cls._last_traceback(reason)
        if cls._is_k8s_error(reason):
            errors = _K8S_ERRORS_RE.findall(reason)
            return ("\n".join(errors), "") if errors else k8s_slow_extract(reason)
        pytest_lines = cls._detect_pytest_errors(reason)
        if pytest_lines:
            return cls._parse_pytest_error(pytest_lines)
        return "", reason

    @staticmethod
    def _last_traceback(reason: str) -> str:
        """The text from the first "Traceback" line followed by a "File" line or another
        "Traceback (", or "" when there is none."""
        lines = reason.splitlines()
        for index, (line, next_line) in enumerate(zip(lines, lines[1:], strict=False)):
            next_line = next_line.strip()
            if line.strip().startswith("Traceback") and (
                    next_line.startswith("File") or "Traceback (" in next_line):
                return "\n".join(lines[index:])
        return ""

    @staticmethod
    def _is_k8s_error(reason: str) -> bool:
        return bool(reason.count("errors.errorString") or reason.count("errors.StatusError")
                    or reason.count("k8s.io") or _K8S_LOG_LINE_RE.search(reason))

    @staticmethod
    def _detect_pytest_errors(reason: str) -> list[str]:
        """The "E   ..." lines of a pytest failure."""
        return _PYTEST_ERROR_RE.findall(reason)

    @staticmethod
    def _parse_pytest_error(lines: list[str]) -> tuple[str, str]:
        """(message, trace) of pytest "E" lines: the last "Word: text" line is the message,
        the other lines the trace."""
        message = ""
        trace = ""
        for line in lines:
            line = line[1:].strip()
            if _PYTEST_MESSAGE_RE.match(line):
                message = line
            else:
                trace += line + "\n"
        return message, trace


class RawXMLImporter(XMLImporter):
    """jUnit XML whose test names are used as they are (k8s conformance, pytest)."""

    def __init__(self, test_manager: TestsManager, source: IO[Any],
                 options: ImportOptions | None = None, **legacy: Any) -> None:
        super().__init__(test_manager, source, options, **legacy)
        self.options = replace(self.options, raw_names=True)


class JSONImporter(ImporterBase):
    def parse(self) -> None:
        data = json.load(self.source)

        # Use filename as name for the execution
        _execution_name = self.execution_name(self.source.name)
        _execution_date = self.execution_date()

        verification = next(iter(data['verifications']))

        # iterate through test cases and add up results
        for _test_name, _test_value in data['tests'].items():
            _test_value_results = _test_value['by_verification'][verification]
            _status = Status.parse(_test_value_results['status'])
            if _status in self.options.status_filters:
                continue
            self.tm.add_result(
                _execution_name,
                parse_test_id(_test_name) or TestId(""),
                Result(_status, parse_seconds(_test_value_results['duration']),
                       _test_value_results.get('details', ''),
                       _test_value_results.get('traceback', '')))

        self.add_execution(_execution_name, _execution_date)


class CSVImporter(ImporterBase):
    subtype: int | None = None

    def __init__(self, test_manager: TestsManager, source: IO[Any],
                 options: ImportOptions | None = None, **legacy: Any) -> None:
        super().__init__(test_manager, source, options, **legacy)

        # read all rows, then detect file sub-type
        # by the first row that starts with 'Class' or a tempest test name
        self.rows = [row for row in csv.reader(self.source, delimiter=',')
                     if row]

        for row in self.rows:
            if row[0] == 'Class':
                self.subtype = CSV_OWN
                break
            if row[0].startswith("tempest."):
                self.subtype = CSV_XUNIT
                break

    def parse(self) -> None:
        if self.subtype == CSV_OWN:
            self.parse_own_csv()
        elif self.subtype == CSV_XUNIT:
            self.parse_xunit_csv()

    @staticmethod
    def _header_date(cell: str) -> datetime | None:
        """The run date of a CSV header cell ("dd\\nmm\\nYYYY\\nHH:MM\\nGMT"), or None."""
        try:
            date = datetime.strptime(" ".join(cell.split()), "%d %m %Y %H:%M GMT")
        except ValueError:
            return None
        return date.replace(tzinfo=UTC)

    def _own_csv_runs(self, header: list[str],
                      row: list[str]) -> list[tuple[str, datetime, int, int | None]]:
        """[(name, date, column, details column or None)] for the run columns of an own CSV
        export, worked out from the header and the first test row."""
        # old exports without the required/added column: <number>,<test>,<status>,<message>
        first = 3 if row[2] in (Status.REQUIRED, Status.ADDED, "") else 2
        count = len(row) - first
        cells = header[len(header) - count:] if count else []
        # -d adds a file name column after each run's date column
        detailed = count >= 2 and count % 2 == 0 and self._header_date(cells[1]) is None
        step = 2 if detailed else 1
        base = self.execution_name(self.source.name)
        names: dict[str, int] = {}
        runs = []
        for number, index in enumerate(range(0, count, step), start=1):
            date = self.options.run_date or self._header_date(cells[index]) or self.execution_date()
            if count // step == 1:
                name = base
            elif detailed and cells[index + 1]:
                name = cells[index + 1]
            else:
                name = f"{base} #{number}"
            # two runs from files with the same name stay apart
            names[name] = names.get(name, 0) + 1
            if names[name] > 1:
                name = f"{name} #{names[name]}"
            runs.append((name, date, first + index, first + index + 1 if detailed else None))
        return runs

    def parse_own_csv(self) -> None:
        """Every run of a CSV written by the CSV report, with the required list when the
        export had one (its date is in the header's third cell)."""
        header = self.rows[0]
        runs = None
        required_date = self._header_date(header[2]) if len(header) > 2 else None
        _class_name = ''
        for row in self.rows[1:]:
            if row[0].lower() == 'class':
                _class_name = row[1]
                continue
            if not row[0].isdigit():
                raise ValueError(
                    "Invalid CSV structure. Please, follow format:\n"
                    "\tClass,<class name>,,\n"
                    "\t<number>,<test_name>,<R or A>,<status>,<message>")
            if runs is None:
                runs = self._own_csv_runs(header, row)
            # options were written after the name: test_name(options)
            options_match = re.fullmatch(r"(test_\w*)(\(.*\))", row[1])
            _test_name, _options = options_match.groups() if options_match else (row[1], '')
            if required_date is not None and row[2] == Status.REQUIRED:
                self.tm.add_result(REQUIRED_RUN, TestId(_class_name, _test_name, options=_options),
                                   Result(Status.REQUIRED, 0.0))
            for name, _date, column, details in runs:
                _status = Status.parse(row[column]) if column < len(row) else ''
                if not _status or _status in self.options.status_filters:
                    continue
                _message = row[details] if details is not None and details < len(row) else ''
                self.tm.add_result(name, TestId(_class_name, _test_name, options=_options),
                                   Result(_status, None, _message))

        if required_date is not None:
            self.add_execution(REQUIRED_RUN, required_date)
        for name, date, _column, _details in runs or []:
            self.add_execution(name, date)

    def parse_xunit_csv(self) -> None:
        _execution_name = self.execution_name(self.source.name)
        _execution_date = self.execution_date()

        for row in self.rows:
            # parse the data, skip the header and other non-test rows
            if not row[0].startswith("tempest."):
                continue
            _splitted_test_name = row[0].rsplit('.', 1)
            _class_name = _splitted_test_name[0]
            _test_name = _splitted_test_name[1]
            _status = Status.parse(row[1])
            _message = row[2]
            if _status in self.options.status_filters:
                continue

            # matched by name only: the file has no options or uuid
            self.tm.add_result(_execution_name, TestId(_class_name, _test_name),
                               Result(_status, None, _message), bare=True)

        self.add_execution(_execution_name, _execution_date)


# subunit has no type information, so its result class is Any to mypy
class TParserResult(TestByTestResult):  # type: ignore[misc]
    def __init__(self, name: str, tm: TestsManager,
                 status_filters: Iterable[str] | None = None) -> None:
        super().__init__(self._on_test)
        self._execution_name = name
        self.tm = tm
        self.status_filters = list(status_filters or [])
        self.counter = 0

    def _on_test(self, test: Any, status: str, start_time: datetime | None,
                 stop_time: datetime | None, tags: Iterable[str] | None,
                 details: dict[str, Any]) -> None:
        _id = test.id()
        test_id = parse_test_id(_id) or TestId("")
        # subunit tags, not the id's; a setUpClass failure is kept as a test named "none"
        if _id.startswith("setUpClass"):
            test_id = TestId(test_id.cls, "none", tags=tuple(tags or ()))
        else:
            test_id = TestId(test_id.cls, test_id.name, test_id.uuid, test_id.options,
                             tuple(tags or ()))

        _status = Status.parse(status)

        _message = ''
        _tb = ''

        if _status in self.status_filters:
            return

        if _status in (Status.FAIL, Status.ERROR) and 'traceback' in details:
            _tb = details['traceback'].as_text()
        elif _status == Status.SKIP and 'reason' in details:
            _message = details['reason'].as_text()

        _time = None
        if start_time is not None and stop_time is not None:
            _time = (stop_time - start_time).total_seconds()

        self.tm.add_result(self._execution_name, test_id, Result(_status, _time, _message, _tb))

        self.counter += 1


class SubunitImporter(ImporterBase):

    def __init__(self, test_manager: TestsManager, source: IO[Any],
                 options: ImportOptions | None = None, **legacy: Any) -> None:
        super().__init__(test_manager, source, options, **legacy)
        self.source = make_stream_binary(source)

    def parse(self) -> None:
        _execution_date = self.execution_date()
        _execution_name = self.execution_name(getattr(self.source, "name", "<stdin>"))

        _result = TParserResult(
            _execution_name, self.tm, status_filters=self.options.status_filters)
        run_tests_from_stream(
            self.source,
            StreamToExtendedDecorator(_result),
            protocol_version=2,
            passthrough_subunit=False
        )
        log.debug("%s: %d tests", _execution_name, _result.counter)

        self.add_execution(_execution_name, _execution_date)
