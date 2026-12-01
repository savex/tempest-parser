import os

import pytest

from tempest_parser.config import Config, ConfigError, load_config
from tempest_parser.resources import DEFAULT_CONFIG, resource_path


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


def test_known_issues_path(tmp_path):
    # relative: under the config file's folder; absolute: as is; empty: none
    path = _conf(tmp_path, "[ParserConfig]\nknown_issues=known.txt\n")
    assert load_config(path).known_issues == str(tmp_path / "known.txt")
    absolute = str(tmp_path / "other" / "known.txt")
    path = _conf(tmp_path, f"[ParserConfig]\nknown_issues={absolute}\n")
    assert load_config(path).known_issues == absolute
    path = _conf(tmp_path, "[ParserConfig]\nknown_issues= \n")
    assert load_config(path).known_issues is None
    assert load_config().known_issues is None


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


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="Config file not found"):
        load_config(str(tmp_path / "none.conf"))



@pytest.mark.parametrize("value", ["yeah", "t", "y", "uh-huh", "maybe", ""])
def test_bad_boolean_is_an_error(tmp_path, value):
    # removed in 3.5.0: the true words configparser doesn't know (yeah, t, y, ...)
    path = _conf(tmp_path, f"[ParserConfig]\ndefault_detailed={value}\n")
    with pytest.raises(ConfigError, match=f"default_detailed={value} is not a boolean"):
        load_config(path)


@pytest.mark.parametrize("value, expected", [
    ("grid", "grid"), ("TABLE", "table"), (" table ", "table"),
])
def test_html_layout(tmp_path, value, expected):
    path = _conf(tmp_path, f"[ParserConfig]\ndefault_html_layout={value}\n")
    assert load_config(path).html_layout == expected


def test_bad_html_layout_is_an_error(tmp_path):
    path = _conf(tmp_path, "[ParserConfig]\ndefault_html_layout=cards\n")
    with pytest.raises(ConfigError, match="default_html_layout=cards is not one of: grid, table"):
        load_config(path)
