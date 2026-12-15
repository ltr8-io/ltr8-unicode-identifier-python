"""
The hub's data files, read here by a few lines of their own, so that what the library's tables say
is set against the files and not against code that made them.
"""

from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / ".references" / "ucd"
VERSIONS = {
    "15.0": "15.0.0",
    "15.1": "15.1.0",
    "16.0": "16.0.0",
    "17.0": "17.0.0",
    "18.0": "18.0.0",
}


def lines(version: str, name: str) -> Iterator[tuple[int, int, list[str]]]:
    """The ranges of a file of ``ucd/``, each with its fields, comments and blanks dropped."""
    text = (DATA / VERSIONS[version] / name).read_text(encoding="utf-8")
    for line in text.splitlines():
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        fields = [field.strip() for field in body.split(";")]
        first, _, last = fields[0].partition("..")
        yield int(first, 16), int(last or first, 16), fields[1:]


def code_points(version: str, name: str, value: str) -> set[int]:
    """The code points of a file whose first field is the value."""
    found: set[int] = set()
    for first, last, fields in lines(version, name):
        if fields and fields[0] == value:
            found.update(range(first, last + 1))
    return found
