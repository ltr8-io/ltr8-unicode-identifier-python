"""What a call costs in time and in memory, and what a value it keeps holds."""

import gc
import re
import subprocess
import sys
import tracemalloc
from pathlib import Path

from ltr8.unicode_identifier import IdentifierFormat, IdentifierProfile, Unicode

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "ltr8" / "unicode_identifier"


def _retained(make: object) -> int:
    """The bytes still held after ``make`` returns what it makes, and the call's own are gone."""
    gc.collect()
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        kept = make()  # type: ignore[operator]
        gc.collect()
        held = tracemalloc.get_traced_memory()[0] - before
        del kept
        return int(held)
    finally:
        tracemalloc.stop()


def test_the_dearest_text_of_each_entry_point_holds_what_the_readme_states() -> None:
    # Memory alone: it is the same on every run. No test reads a clock, and the script, run by hand,
    # states the time.
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "measure.py"), "--memory"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-2000:]
    assert "every ceiling holds" in done.stdout


def test_a_kept_value_holds_no_more_than_its_size() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=2048)
    large = "-" * 100_000 + "abcdefgh" * 100 + "-" * 100_000

    def read() -> str:
        return fmt.read_identifier(large, 100_000, 100_800)

    held = _retained(read)
    # The value is a str of 800 characters: 49 bytes of header and one byte for each.
    assert held <= 800 + 64
    value = read()
    assert value == "abcdefgh" * 100 and sys.getsizeof(value) <= 800 + 64


def test_a_value_that_a_form_made_holds_no_more_than_its_size() -> None:
    fmt = IdentifierFormat(
        profile=IdentifierProfile(normalization="NFKC_CASEFOLD"), max_length=2048
    )
    text = "ABCD" * 500
    fmt.read_identifier("A")  # the table of the form is made once, when it is first asked
    held = _retained(lambda: fmt.read_identifier(text))
    assert held <= len(text) + 64


def test_a_scope_holds_each_name_once_with_its_skeleton() -> None:
    names = [f"name{index:05d}" for index in range(2000)]
    Unicode.of("17.0").skeleton("a")  # the tables of a version are made once, when first asked

    def fill() -> object:
        scope = Unicode.of("17.0").confusable_scope()
        for name in names:
            scope.add(name)
        return scope

    gc.collect()
    held = _retained(fill)
    per_name = held / len(names)
    # A name and its skeleton, each a str of 9 characters, and an entry of a dict between them.
    assert per_name <= 2 * (49 + 9) + 200, per_name


def test_no_pattern_of_the_library_is_a_possessive_one() -> None:
    # CPython 3.11.0 to 3.11.4 mis-compiles a possessive quantifier or an atomic group of ``re``,
    # and 3.11 is below the oldest Python here. No pattern uses either, so none relies on a fix.
    for path in sorted(SRC.glob("*.py")):
        if path.name.startswith("_data_") or path.name == "_ucd.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "re.compile" in line or "re.match" in line or "re.search" in line:
                assert not re.search(r"\(\?>|[*+?}]\+", line), f"{path.name}:{number}: {line}"


def test_the_library_imports_nothing_but_the_standard_library_and_ltr8_unicode_units() -> None:
    standard = set(sys.stdlib_module_names)
    for path in sorted(SRC.glob("*.py")):
        if path.name.startswith("_data_") or path.name == "_ucd.py":
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            found = re.match(r"\s*(?:from|import)\s+([A-Za-z_][\w]*)", line)
            if found and not line.lstrip().startswith("from ."):
                if found.group(1) == "ltr8":
                    # The one dependency, of the ltr8 family, which only the read imports.
                    assert line.startswith("from ltr8.unicode_units import "), line
                    assert path.name == "_read.py", path.name
                else:
                    assert found.group(1) in standard, line
