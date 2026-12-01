"""Statuses, report columns and input formats, each defined once."""
import os
from enum import Enum, StrEnum


class Status(StrEnum):
    """Result of one test in one run, as stored and shown in the reports.

    Results are kept as plain strings, so values read from files that aren't listed here
    still work; these are the ones the importers produce and the reports look for.
    """
    OK = "OK"
    FAIL = "FAIL"
    ERROR = "ERROR"
    SKIP = "SKIP"
    X_FAIL = "X_FAIL"   # expected failure
    X_OK = "X_OK"       # unexpected success
    REQUIRED = "R"      # listed in the baseline test list (the "required" run)
    ADDED = "A"         # not in the baseline test list (CSV reports)

    @classmethod
    def parse(cls, text: str) -> str:
        """The status for a result word from any input format, ignoring case and spaces
        ("success" -> OK, "failure" -> FAIL, "uxsuccess" -> X_OK, ...). An unknown word is kept,
        upper-cased."""
        word = text.strip()
        return _STATUS_WORDS.get(word.lower(), word.upper())


# result words of the input formats: subunit, stestr logs, Rally JSON, xunit CSV, jUnit XML
# element names and the statuses themselves
_STATUS_WORDS: dict[str, Status] = {
    "ok": Status.OK, "success": Status.OK,
    "fail": Status.FAIL, "failed": Status.FAIL, "failure": Status.FAIL,
    "error": Status.ERROR, "system-err": Status.ERROR,
    "skip": Status.SKIP, "skipped": Status.SKIP,
    "xfail": Status.X_FAIL, "x_fail": Status.X_FAIL,
    "uxsuccess": Status.X_OK, "usuccess": Status.X_OK, "x_ok": Status.X_OK,
}


class Column(Enum):
    """Summary columns of the HTML reports; the value is the label."""
    PASS = "Pass"
    FAIL = "Fail"
    ERROR = "Error"
    NA = "NA"
    SKIP = "Skip"
    ADDED = "Added"

    @property
    def css(self) -> str:
        return self.value.lower()


class InputFormat(StrEnum):
    """Input formats; the value is the `-f` option value."""
    SUBUNIT = "subunit"
    CSV = "csv"
    RALLY_JSON = "json"
    XML_TEMPEST = "t_xml"
    XML_RAW = "r_xml"
    LOG = "log"

    @property
    def label(self) -> str:
        """File extension without the dot, as shown in messages."""
        return "xml" if self in (InputFormat.XML_TEMPEST, InputFormat.XML_RAW) else self.value

    @property
    def extension(self) -> str:
        return "." + self.label

    @classmethod
    def from_filename(cls, filename: str) -> "InputFormat | None":
        """Format for a file name by its extension (`.xml` is tempest XML), or None."""
        extension = os.path.splitext(filename)[1]
        for fmt in (cls.SUBUNIT, cls.CSV, cls.RALLY_JSON, cls.XML_TEMPEST, cls.LOG):
            if fmt.extension == extension:
                return fmt
        return None


# name of the run that holds the baseline test list (-i)
REQUIRED_RUN = "required"
