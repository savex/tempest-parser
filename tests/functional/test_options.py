import io
from datetime import UTC, datetime

import pytest

from tempest_parser import tparser
from tempest_parser.const import InputFormat
from tempest_parser.manager.importers import RawXMLImporter, XMLImporter
from tempest_parser.manager.options import ImportOptions
from tempest_parser.manager.test_manager import TestsManager
from tempest_parser.parser.tempest_log_parser import TempestLogParser

DATE = datetime(2026, 1, 2, tzinfo=UTC)


def test_options_defaults_and_filters_tuple():
    assert ImportOptions() == ImportOptions((), None, None, None, False, None)
    assert ImportOptions(status_filters=["OK"]).status_filters == ("OK",)


def test_every_format_has_an_importer():
    assert set(tparser.IMPORTERS) == set(InputFormat)
    importer = tparser.make_importer(InputFormat.XML_RAW, TestsManager(), io.StringIO())
    assert isinstance(importer, RawXMLImporter) and importer.options.raw_names


def test_make_importer_unknown_format():
    with pytest.raises(tparser.CLIError, match="Unknown input format"):
        tparser.make_importer(None, TestsManager(), io.StringIO())


def test_make_importer_passes_options():
    options = ImportOptions(status_filters=("OK",), run_name="nightly", xml_time_unit="ms")
    importer = tparser.make_importer(InputFormat.XML_TEMPEST, TestsManager(), io.StringIO(),
                                     options)
    assert importer.options is options


@pytest.mark.parametrize("make", [
    lambda kw: XMLImporter(TestsManager(), io.StringIO(), **kw),
    lambda kw: TempestLogParser(TestsManager(), io.StringIO(), **kw),
    lambda kw: tparser.make_importer(InputFormat.XML_TEMPEST, TestsManager(), io.StringIO(),
                                     **kw),
])
def test_legacy_keywords_deprecated(make):
    with pytest.deprecated_call(match="ImportOptions"):
        importer = make({"status_filters": ["OK"], "run_name": "nightly", "run_date": DATE})
    assert importer.options == ImportOptions(("OK",), "nightly", DATE)


def test_legacy_importer_keywords_deprecated():
    with pytest.deprecated_call(match="XMLImporter: keyword arguments"):
        importer = XMLImporter(TestsManager(), io.StringIO(), use_raw_names=True,
                               force_single_execution="folder", time_unit="ms")
    assert importer.options == ImportOptions(force_single="folder", raw_names=True,
                                             xml_time_unit="ms")


def test_legacy_do_parse_file_keywords_deprecated(tmp_path):
    path = tmp_path / "run.xml"
    path.write_text('<testsuite><testcase classname="tempest.a.B" name="test_c" time="1.5"/>'
                    '</testsuite>', encoding="utf-8")
    tm = TestsManager()
    with pytest.deprecated_call(match="do_parse_file"):
        tparser.do_parse_file(str(path), tm, force_single="folder", filters=["FAIL"],
                              run_date=DATE, xml_time_unit="s")
    assert list(tm.executions) == ["folder"]
    assert tm.executions["folder"].date == DATE


def test_options_and_legacy_keywords_rejected():
    with pytest.raises(TypeError, match="not both"):
        XMLImporter(TestsManager(), io.StringIO(), ImportOptions(), run_name="x")
    with pytest.raises(TypeError, match="unexpected keyword arguments: colour"):
        XMLImporter(TestsManager(), io.StringIO(), colour="red")
