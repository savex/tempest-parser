"""Test ids: "package.module.Class.test_name[id-x,tag](options)" split into their parts."""
import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TestId:
    """The parts of a test id.

    For a class fixture failure ("setUpClass (package.module.Class)") `setup` is the fixture
    ("setUpClass" or "tearDownClass"), `cls` the class and the other parts are empty.
    """
    __test__ = False  # not a pytest test class

    cls: str
    name: str = ""
    uuid: str = ""
    options: str = ""
    tags: tuple[str, ...] = ()
    setup: str = ""


# "setUpClass (class)", or an optional unittest2 prefix of three parts, then
# class.test_name[tags](options): the class is dotted words, the test name the last dotted part
# (no brackets, parentheses or spaces), the tags and the options are optional.
_TEST_ID_RE = re.compile(
    r"^(?:(?P<setup>setUpClass|tearDownClass)\s*\((?P<setup_cls>[^)\s]*)\)"
    r"|(?:unittest2(?:\.[^.\s]+){2}\.)?"
    r"(?P<cls>[A-Za-z_][\w.]*?)\."
    r"(?P<test>(?P<name>[^.\[\]()\s]+)(?:\[(?P<tags>[^\]]*)\])?(?P<options>\(.*\))?))$")
# packages whose tests are known when `any_package` is off: tempest, cvp_checks and plugins
_KNOWN_PACKAGE_RE = re.compile(r"(?:tempest|cvp_checks)\w*|\w*_tempest_(?:plugin|tests)")


def parse_test_id(text: str, raw: bool = False, any_package: bool = False) -> TestId | None:
    """The parts of a test id, or None when `text` isn't one.

    Only tempest, cvp_checks and tempest plugin packages count unless `any_package` is set.
    With `raw` the test name keeps its tags and options, and no uuid, options or tags are
    split off. The uuid is the last "id-..." tag; the other tags are kept in order.
    """
    match = _TEST_ID_RE.match(text)
    if match is None:
        return None
    if match.group("setup") is not None:
        return TestId(match.group("setup_cls"), setup=match.group("setup"))
    cls = match.group("cls")
    if not any_package and not _KNOWN_PACKAGE_RE.fullmatch(cls.split(".", 1)[0]):
        return None
    if raw:
        return TestId(cls, match.group("test"))
    uuid = ""
    tags = []
    for tag in (match.group("tags") or "").split(","):
        if tag.startswith("id-"):
            uuid = tag
        elif tag:
            tags.append(tag)
    return TestId(cls, match.group("name"), uuid, match.group("options") or "", tuple(tags))
