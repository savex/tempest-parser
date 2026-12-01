import logging
import os

import pytest

from tempest_parser.config import Config, load_config
from tempest_parser.resources import DEFAULT_CONFIG, resource_path
from tempest_parser.utils.config import ParserConfigFile


def _conf(tmp_path, text):
    path = tmp_path / "c.conf"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_defaults():
    config = load_config()
    assert config == load_config(DEFAULT_CONFIG) == Config()
    assert config.detailed is False
    assert os.path.isabs(config.test_list) and os.path.isfile(config.test_list)
    assert config.test_list == resource_path("res", "all_tests_tag_18.list")


def test_custom_file(tmp_path):
    # absolute on this platform (on Windows "/abs/list" has no drive, so it isn't)
    test_list = str(tmp_path / "abs.list")
    path = _conf(tmp_path, f"[ParserConfig]\ndefault_test_list={test_list}\ndefault_detailed=yes\n")
    assert load_config(path) == Config(test_list, True)


def test_relative_list_is_under_the_package(tmp_path):
    path = _conf(tmp_path, "[ParserConfig]\ndefault_test_list=res/other.list\n")
    assert load_config(path).test_list == resource_path("res", "other.list")


@pytest.mark.parametrize("text", ["", "[ParserConfig]\n", "[Other]\ndefault_detailed=true\n"])
def test_missing_keys_keep_defaults(tmp_path, text):
    assert load_config(_conf(tmp_path, text)) == Config()


@pytest.mark.parametrize("value, expected", [
    ("true", True), ("On", True), ("1", True), ("no", False), ("OFF", False), ("0", False),
])
def test_booleans(tmp_path, value, expected, caplog):
    path = _conf(tmp_path, f"[ParserConfig]\ndefault_detailed={value}\n")
    assert load_config(path).detailed is expected
    assert not caplog.records


@pytest.mark.parametrize("value, expected", [
    # true words accepted before 3.1.0: still true, with a warning
    ("yeah", True), ("Y", True), ("t", True), ("uh-huh", True),
    # anything else: false, as before, with a warning
    ("maybe", False), ("nope", False),
])
def test_bad_booleans_warn(tmp_path, value, expected, caplog):
    path = _conf(tmp_path, f"[ParserConfig]\ndefault_detailed={value}\n")
    with caplog.at_level(logging.WARNING):
        assert load_config(path).detailed is expected
    assert "is not a boolean" in caplog.text and "4.0.0" in caplog.text


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="Config file not found"):
        load_config(str(tmp_path / "none.conf"))


def test_parser_config_file_deprecated(tmp_path):
    path = _conf(tmp_path, "[ParserConfig]\ndefault_detailed=yes\n")
    with pytest.deprecated_call(match="load_config"):
        config = ParserConfigFile(path)
    assert config.get_detailed_column_default_value() is True
    assert config.get_all_tests_list_filepath() == Config().test_list
