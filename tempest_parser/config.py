"""The configuration file: the baseline test list and the default of `--detailed`.

    [ParserConfig]
    default_test_list=res/all_tests_tag_18.list
    default_detailed=false
"""
import configparser
import logging
import os
from dataclasses import dataclass

from tempest_parser.resources import DEFAULT_CONFIG, resource_path

log = logging.getLogger(__name__)

SECTION = "ParserConfig"
DEFAULT_TEST_LIST = "res/all_tests_tag_18.list"
# true words accepted before 3.1.0 that configparser doesn't know; they go in 4.0.0
_LEGACY_TRUE = {"t", "y", "yeah", "yup", "certainly", "uh-huh"}


@dataclass(frozen=True, slots=True)
class Config:
    """The settings of a configuration file.

    `test_list`: absolute path of the baseline test list (a relative one in the file is under
    the package). `detailed`: whether reports have a messages column without `-d`.
    """
    test_list: str = resource_path(DEFAULT_TEST_LIST)
    detailed: bool = False


def _boolean(parser: configparser.ConfigParser, key: str, default: bool) -> bool:
    """A boolean the way configparser reads them (1/yes/true/on, 0/no/false/off). Other
    values: the true words accepted before 3.1.0 are true, anything else false, each with a
    warning; 4.0.0 rejects them."""
    try:
        return parser.getboolean(SECTION, key, fallback=default)
    except ValueError:
        value = parser.get(SECTION, key).strip().lower()
    result = value in _LEGACY_TRUE
    log.warning("Config %s=%s is not a boolean (true/false, yes/no, on/off, 1/0); read as %s. "
                "Values like this are rejected from 4.0.0", key, value, result)
    return result


def load_config(path: str | None = None) -> Config:
    """The settings of a configuration file (the packaged one by default); keys the file
    doesn't set keep their defaults. Raises FileNotFoundError when the file isn't there."""
    path = path or DEFAULT_CONFIG
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Config file not found: '{path}'")
    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8")
    test_list = parser.get(SECTION, "default_test_list", fallback=DEFAULT_TEST_LIST)
    if not os.path.isabs(test_list):
        test_list = resource_path(test_list)
    return Config(test_list, _boolean(parser, "default_detailed", False))
