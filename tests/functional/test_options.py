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





def test_old_keyword_arguments_gone():
    # removed in 4.0.0: importers take ImportOptions only
    with pytest.raises(TypeError):
        XMLImporter(TestsManager(), io.StringIO(), run_name="x")
    with pytest.raises(TypeError):
        TempestLogParser(TestsManager(), io.StringIO(), status_filters=["OK"])
    with pytest.raises(TypeError):
        tparser.make_importer(InputFormat.LOG, TestsManager(), io.StringIO(), filters=["OK"])
