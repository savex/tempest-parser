"""Deprecated since 3.1.0, removed in 4.0.0: use `tempest_parser.config.load_config`."""
import warnings

from tempest_parser.config import load_config


class ParserConfigFile:
    """Deprecated since 3.1.0, removed in 4.0.0: use `tempest_parser.config.load_config`,
    which returns a `Config`."""

    def __init__(self, filepath: str) -> None:
        warnings.warn("tempest_parser.utils.config.ParserConfigFile is deprecated and goes in "
                      "4.0.0; use tempest_parser.config.load_config", DeprecationWarning,
                      stacklevel=2)
        self.config_file_path = filepath
        self._config = load_config(filepath)

    def get_all_tests_list_filepath(self) -> str:
        return self._config.test_list

    def get_detailed_column_default_value(self) -> bool:
        return self._config.detailed
