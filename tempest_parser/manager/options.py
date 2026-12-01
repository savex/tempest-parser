"""Import options shared by every importer."""
import sys
import warnings
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import FrameType
from typing import Any

# --xml-time-unit: divisor from the file's time attributes to seconds
XML_TIME_UNITS = {"s": 1.0, "ms": 1000.0}


@dataclass(frozen=True, slots=True)
class ImportOptions:
    """How to import a file; each importer reads the options it uses.

    `status_filters`: results with these statuses are left out. `run_name` / `run_date`: replace
    the name and date taken from the file (`run_date` in UTC). `force_single`: the run name for
    all the files of a folder (XML). `raw_names`: keep test names as they are (XML).
    `xml_time_unit`: "s" or "ms" for the XML time attributes; None guesses it from the file.
    """
    status_filters: tuple[str, ...] = ()
    run_name: str | None = None
    run_date: datetime | None = None
    force_single: str | None = None
    raw_names: bool = False
    xml_time_unit: str | None = None

    def __post_init__(self) -> None:
        if self.xml_time_unit is not None and self.xml_time_unit not in XML_TIME_UNITS:
            raise ValueError(f"Unknown XML time unit: {self.xml_time_unit!r}")
        # a list given by a caller is kept as a tuple, so the options stay hashable
        object.__setattr__(self, "status_filters", tuple(self.status_filters))


# the keyword arguments importers, make_importer and do_parse_file took before 3.1.0
_LEGACY_NAMES = {
    "status_filters": "status_filters",
    "filters": "status_filters",
    "run_name": "run_name",
    "run_date": "run_date",
    "force_single_execution": "force_single",
    "force_single": "force_single",
    "use_raw_names": "raw_names",
    "time_unit": "xml_time_unit",
    "xml_time_unit": "xml_time_unit",
}


def _caller_level() -> int:
    """The warnings stack level of the first caller outside this package (importer subclasses
    and do_parse_file call through several package frames)."""
    frame: FrameType | None = sys._getframe(1)
    level = 1
    while frame is not None and frame.f_globals.get("__name__", "").startswith("tempest_parser"):
        frame = frame.f_back
        level += 1
    return level


def legacy_options(owner: str, options: ImportOptions | None,
                   kwargs: Mapping[str, Any]) -> ImportOptions:
    """The options to use: `options`, or (deprecated, goes in 4.0.0) ImportOptions made from
    the old keyword arguments, with a DeprecationWarning naming `owner`."""
    if not kwargs:
        return options or ImportOptions()
    unknown = set(kwargs) - set(_LEGACY_NAMES)
    if unknown:
        raise TypeError(f"{owner} got unexpected keyword arguments: {', '.join(sorted(unknown))}")
    if options is not None:
        raise TypeError(f"{owner} takes options or the old keyword arguments, not both")
    warnings.warn(f"{owner}: keyword arguments {', '.join(sorted(kwargs))} are deprecated and go "
                  "in 4.0.0; pass options=ImportOptions(...)", DeprecationWarning,
                  stacklevel=_caller_level())
    values: dict[str, Any] = {}
    for name, value in kwargs.items():
        if value is not None:
            values[_LEGACY_NAMES[name]] = value
    filters: Iterable[str] = values.pop("status_filters", ())
    return ImportOptions(status_filters=tuple(filters), **values)
