"""The known issues file of the errors report: one issue per line, `pattern<TAB>link`.

The pattern is a regular expression searched in a group's key and in its example message; the
link (optional) is shown next to the group. Blank lines and lines starting with `#` are skipped.
"""
import re
from dataclasses import dataclass


class KnownIssuesError(ValueError):
    """A known issues file that can't be used; the message names the file and the line."""


@dataclass(frozen=True, slots=True)
class KnownIssue:
    """One line of the known issues file."""
    pattern: re.Pattern[str]
    link: str
    # the line number in the file, for messages
    line: int

    @property
    def web_link(self) -> bool:
        """Whether the link is an http(s) URL, shown as a link (other text is shown as is)."""
        return self.link.startswith(("http://", "https://"))

    def matches(self, *texts: str) -> bool:
        return any(self.pattern.search(text) for text in texts)


def parse_known_issues(lines: list[str], name: str = "<known issues>") -> tuple[KnownIssue, ...]:
    """The issues of the file's lines; raises KnownIssuesError naming the line of a bad one."""
    issues = []
    for number, line in enumerate(lines, 1):
        line = line.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        pattern, _, link = line.partition("\t")
        if not pattern.strip():
            raise KnownIssuesError(f"{name}:{number}: empty pattern")
        try:
            compiled = re.compile(pattern.strip())
        except re.error as e:
            raise KnownIssuesError(f"{name}:{number}: bad pattern '{pattern.strip()}': {e}") \
                from None
        issues.append(KnownIssue(compiled, link.strip(), number))
    return tuple(issues)


def load_known_issues(path: str) -> tuple[KnownIssue, ...]:
    """The issues of a known issues file; raises FileNotFoundError when it isn't there and
    KnownIssuesError for a bad line."""
    with open(path, encoding="utf-8") as stream:
        return parse_known_issues(stream.readlines(), path)


def find_known(issues: tuple[KnownIssue, ...], *texts: str) -> KnownIssue | None:
    """The first issue whose pattern is found in any of the texts."""
    return next((issue for issue in issues if issue.matches(*texts)), None)
