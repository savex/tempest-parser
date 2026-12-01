"""Files shipped in the package: templates, baseline test lists and the default config."""
import os
from importlib.resources import files

PACKAGE = "tempest_parser"


def resource_path(*parts: str) -> str:
    """The path of a file in the package, e.g. resource_path("res", "all_tests_tag_18.list").

    The package is installed as files (a wheel, an editable install), so this is a real path.
    """
    return os.path.normpath(str(files(PACKAGE).joinpath(*parts)))


# the configuration used without --config-file
DEFAULT_CONFIG = resource_path("etc", "tempest-parser.conf")
