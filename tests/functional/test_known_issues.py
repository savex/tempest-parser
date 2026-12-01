import pytest

from tempest_parser.reports.known_issues import (
    KnownIssuesError,
    find_known,
    load_known_issues,
    parse_known_issues,
)


def test_parse_known_issues():
    issues = parse_known_issues([
        "# comment\n",
        "\n",
        "NotFound: Server <uuid>\thttps://bugs.example.com/1\n",
        "  Timeout(Exception)?  \t  sample-bug-2  \r\n",
        "no link\n",
    ])
    assert [(i.pattern.pattern, i.link, i.line, i.web_link) for i in issues] == [
        ("NotFound: Server <uuid>", "https://bugs.example.com/1", 3, True),
        ("Timeout(Exception)?", "sample-bug-2", 4, False),
        ("no link", "", 5, False),
    ]


def test_find_known():
    issues = parse_known_issues(["first\tone\n", "Time\ttwo\n", "out\tthree\n"])
    # searched in every text; the first issue that matches wins
    assert find_known(issues, "Request timed out", "Timeout") is issues[1]
    assert find_known(issues, "timed out") is issues[2]
    assert find_known(issues, "nothing") is None
    assert find_known((), "anything") is None


@pytest.mark.parametrize("lines, message", [
    (["ok\n", "(unclosed\tlink\n"], "known.txt:2: bad pattern '(unclosed': "),
    (["\tlink\n"], "known.txt:1: empty pattern"),
    (["   \tlink\n"], "known.txt:1: empty pattern"),
])
def test_bad_lines(lines, message):
    with pytest.raises(KnownIssuesError, match="^" + message.replace("(", r"\(")):
        parse_known_issues(lines, "known.txt")


def test_load_known_issues(tmp_path):
    path = tmp_path / "known.txt"
    path.write_text("NotFound\thttps://bugs.example.com/1\n", encoding="utf-8")
    (issue,) = load_known_issues(str(path))
    assert issue.matches("NotFound: x") and not issue.matches("Conflict")
    with pytest.raises(FileNotFoundError):
        load_known_issues(str(tmp_path / "none.txt"))
