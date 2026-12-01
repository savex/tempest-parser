import pytest

from tempest_parser.const import Status
from tempest_parser.manager.names import TestId, parse_test_id

from ..conftest import SERVERS


@pytest.mark.parametrize("text, expected", [
    (SERVERS + ".test_create_server[id-1111,smoke]",
     TestId(SERVERS, "test_create_server", "id-1111", "", ("smoke",))),
    (SERVERS + ".test_ipv6[id-3333](ipv6)", TestId(SERVERS, "test_ipv6", "id-3333", "(ipv6)")),
    (SERVERS + ".test_plain", TestId(SERVERS, "test_plain")),
    (SERVERS + ".test_tags[smoke,id-4444,negative]",
     TestId(SERVERS, "test_tags", "id-4444", "", ("smoke", "negative"))),
    # options without tags, as stestr writes them
    (SERVERS + ".test_ipv6(ipv6)", TestId(SERVERS, "test_ipv6", "", "(ipv6)")),
    # dots in the options stay in the options
    (SERVERS + ".test_mtu[id-6666](1.5)", TestId(SERVERS, "test_mtu", "id-6666", "(1.5)")),
    (SERVERS + ".test_empty[]", TestId(SERVERS, "test_empty")),
    ("setUpClass (" + SERVERS + ")", TestId(SERVERS, setup="setUpClass")),
    ("tearDownClass (" + SERVERS + ")", TestId(SERVERS, setup="tearDownClass")),
    ("setUpClass(" + SERVERS + ")", TestId(SERVERS, setup="setUpClass")),
    ("unittest2.loader.ModuleImportFailure." + SERVERS + ".test_x[id-5555]",
     TestId(SERVERS, "test_x", "id-5555")),
    ("cvp_checks.tests.test_mtu.test_mtu", TestId("cvp_checks.tests.test_mtu", "test_mtu")),
    ("neutron_tempest_plugin.api.test_trunk.TrunkTestJSON.test_create_trunk",
     TestId("neutron_tempest_plugin.api.test_trunk.TrunkTestJSON", "test_create_trunk")),
    ("sample_tempest_tests.api.SampleTest.test_y",
     TestId("sample_tempest_tests.api.SampleTest", "test_y")),
])
def test_parse_test_id(text, expected):
    assert parse_test_id(text) == expected


@pytest.mark.parametrize("text", [
    "", "tempest", "tempest_plugin_x", "other.module.Class.test_x",
    # whole log lines are not ids
    SERVERS + ".test_create_server[id-1111,smoke]    1.500",
    "{1} " + SERVERS + ".test_a [0.2s] ... ok",
    SERVERS + ".test_x[id-1]extra",
])
def test_parse_test_id_not_an_id(text):
    assert parse_test_id(text) is None


def test_parse_test_id_any_package():
    assert parse_test_id("other.module.Class.test_x") is None
    assert parse_test_id("other.module.Class.test_x[id-7](a)", any_package=True) == \
        TestId("other.module.Class", "test_x", "id-7", "(a)")


@pytest.mark.parametrize("prefix", ["", "unittest2.loader.ModuleImportFailure."])
def test_parse_test_id_raw(prefix):
    assert parse_test_id(prefix + SERVERS + ".test_x[id-1,smoke](1.5)", raw=True) == \
        TestId(SERVERS, "test_x[id-1,smoke](1.5)")


@pytest.mark.parametrize("word, expected", [
    ("success", Status.OK), ("ok", Status.OK), ("OK", Status.OK), (" Success ", Status.OK),
    ("fail", Status.FAIL), ("failed", Status.FAIL), ("failure", Status.FAIL),
    ("FAIL", Status.FAIL),
    ("error", Status.ERROR), ("system-err", Status.ERROR),
    ("skip", Status.SKIP), ("skipped", Status.SKIP), ("SKIPPED", Status.SKIP),
    ("xfail", Status.X_FAIL), ("X_FAIL", Status.X_FAIL),
    ("uxsuccess", Status.X_OK), ("usuccess", Status.X_OK), ("X_OK", Status.X_OK),
    # unknown words are kept, upper-cased
    ("inprogress", "INPROGRESS"), ("R", "R"),
])
def test_status_parse(word, expected):
    assert Status.parse(word) == expected
