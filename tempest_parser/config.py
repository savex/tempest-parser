"""The configuration file: the baseline test list, the defaults of `-d` and `--html-layout` and
the known issues file of the errors report.

    [ParserConfig]
    default_test_list=res/all_tests_tag_18.list
    default_detailed=false
    default_html_layout=grid
    known_issues=
"""
import configparser
import os
from dataclasses import dataclass

from tempest_parser.resources import DEFAULT_CONFIG, resource_path

SECTION = "ParserConfig"
DEFAULT_TEST_LIST = "res/all_tests_tag_18.list"
# HTML report layouts; grid is the default
LAYOUT_NAMES = ("grid", "table")


class ConfigError(ValueError):
    """A configuration value that can't be used; the message names the key and the value."""


@dataclass(frozen=True, slots=True)
class Config:
    """The settings of a configuration file.

    `test_list`: absolute path of the baseline test list (a relative one in the file is under
    the package). `detailed`: whether reports have a messages column without `-d`.
    `html_layout`: the HTML report layout without `--html-layout` or `TPARSER_HTML_LAYOUT`.
    `known_issues`: the known issues file without `--known-issues` (a relative path in the file is
    under the config file's folder), or None.
    """
    test_list: str = resource_path(DEFAULT_TEST_LIST)
    detailed: bool = False
    html_layout: str = "grid"
    known_issues: str | None = None


def _boolean(parser: configparser.ConfigParser, key: str, default: bool) -> bool:
    """A boolean the way configparser reads them: 1/yes/true/on or 0/no/false/off, any case."""
    try:
        return parser.getboolean(SECTION, key, fallback=default)
    except ValueError:
        value = parser.get(SECTION, key)
        raise ConfigError(f"Config {key}={value} is not a boolean "
                          "(true/false, yes/no, on/off, 1/0)") from None


def _layout(parser: configparser.ConfigParser) -> str:
    value = parser.get(SECTION, "default_html_layout", fallback="grid").strip().lower()
    if value not in LAYOUT_NAMES:
        raise ConfigError(f"Config default_html_layout={value} is not one of: "
                          f"{', '.join(LAYOUT_NAMES)}")
    return value


def load_config(path: str | None = None) -> Config:
    """The settings of a configuration file (the packaged one by default); keys the file
    doesn't set keep their defaults. Raises FileNotFoundError when the file isn't there and
    ConfigError for a value that can't be used."""
    path = path or DEFAULT_CONFIG
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Config file not found: '{path}'")
    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8")
    test_list = parser.get(SECTION, "default_test_list", fallback=DEFAULT_TEST_LIST)
    if not os.path.isabs(test_list):
        test_list = resource_path(test_list)
    known_issues = parser.get(SECTION, "known_issues", fallback="").strip() or None
    if known_issues is not None and not os.path.isabs(known_issues):
        known_issues = os.path.join(os.path.dirname(os.path.abspath(path)), known_issues)
    return Config(test_list, _boolean(parser, "default_detailed", False), _layout(parser),
                  known_issues)
