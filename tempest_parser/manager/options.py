"""Import options shared by every importer."""
from dataclasses import dataclass
from datetime import datetime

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
