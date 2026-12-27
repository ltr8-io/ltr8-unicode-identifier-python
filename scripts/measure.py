#!/usr/bin/env python3
"""
Searches for the dearest text of each entry point, and states what it costs.

For each entry point it tries a list of shapes of text, each made as long as a budget of UTF-8
bytes allows: the default length of a format, 256, and its upper bound, 2048. The entry points of
a format are given that many code points, which are up to four times the bytes, and then 8192
code points, the input ceiling: a format reads a text of that many whatever its value's length is,
since the length it limits is the value's. It measures the peak memory
that the call allocates, and times it, and prints the dearest of each entry point with its
time as a multiple of what the default format takes to read a text of ``a`` of the same length, and
its peak memory as a multiple of the text's own bytes. It asserts that what it prints is the
dearest it tried, and that the ceilings of CEILINGS, which the README states, hold. It exits 1 where
one does not.

    python scripts/measure.py            the table, and every assertion, time too: run it by hand
    python scripts/measure.py --memory   memory alone, the same on every run: tests, CI and release
    python scripts/measure.py --quick    one run of each, for a check that it still runs
    python scripts/measure.py --ceiling  the worst texts at the input ceiling, in ms, by form

Memory is deterministic and bounds what a test may hold. Time is the least of a few runs, on the
machine that runs it, so a ceiling is a multiple and not a duration, and no test or CI step waits
on a clock. A call that is quadratic in a text shows in the growth of the time of each shape from
256 bytes to 2048, a shape with itself, which is 8 for a call that is linear and is asserted to be
no more than 8 times the slack. A host whose own ``unicodedata.normalize`` is quadratic for a run
of marks is found by timing that call alone, and the calls that normalize and have no limit on
marks are then allowed 128. A format is not one: it refuses more than 30 marks in a row before any
form, and is held to linear on every host.
The shapes were chosen where a form expands (U+FDFA is eighteen characters in NFKC), where it
sorts (a run of marks), where a mark composes backward (Hangul V and T, U+0B3E, U+0F81), and where
a rule looks around a character (a joiner among marks).
"""

import sys
import time
import tracemalloc
import unicodedata
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ltr8.unicode_identifier import (
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierParserError,
    IdentifierProfile,
    Unicode,
    joiner_permitted,
    normalize,
)

BUDGETS = (256, 2048)
# The input ceiling, in code points: a format is given as many, and no other entry point is.
CEILING = 8192
# What the README states: the dearest text of an entry point costs at most this many times in time
# what the default format takes to read a text of `a` of the same length, and at most this many
# times the text's bytes in peak memory.
CEILINGS: dict[str, tuple[float, float]] = {
    "normalize NFC": (4.0, 10.0),
    "normalize NFD": (4.0, 12.0),
    "normalize NFKC": (4.0, 40.0),
    "normalize NFKD": (4.0, 40.0),
    "normalize NFKC_CASEFOLD": (4.0, 20.0),
    "is_valid, default": (12.0, 10.0),
    "is_valid, NFKC_CASEFOLD": (12.0, 20.0),
    "is_valid, NFKC": (12.0, 40.0),
    "is_valid, ID and NFD": (16.0, 12.0),
    "violation": (10.0, 10.0),
    "identifier_end": (6.0, 2.0),
    "skeleton": (24.0, 28.0),
    "restriction_level": (2.0, 24.0),
    "restricted_character": (4.0, 4.0),
    "scripts": (2.0, 16.0),
    "joiner_permitted": (6.0, 10.0),
}
# A call is linear where it grows 8 times for a text 8 times as long. Where the host's own
# ``unicodedata.normalize`` puts a run of marks in order in quadratic time, which 64 times is, the
# calls that normalize and have no limit on marks are allowed twice that: CPython 3.12.0, 3.13.0
# and 3.14.0 are such hosts. A format is none of them: it refuses more than 30 marks in a row before
# any form, so it is held to linear on every host.
NORMALIZING = (
    "normalize NFC",
    "normalize NFD",
    "normalize NFKC",
    "normalize NFKD",
    "normalize NFKC_CASEFOLD",
    "skeleton",
)
SLACK = 3.0  # a run on a busy machine may be slower than the quiet one that set the ceilings


def _shapes(points: bool = False) -> dict[str, Callable[[int], str]]:
    """The shapes of text, each made to a budget of UTF-8 bytes, or of code points where asked."""

    def fill(unit: str, budget: int) -> str:
        return unit * max(
            1, budget // (len(unit) if points else len(unit.encode("utf-8", "surrogatepass")))
        )

    return {
        "a": lambda n: fill("a", n),
        "e acute, composed": lambda n: fill("\u00e9", n),
        "e and acute": lambda n: fill("e\u0301", n),
        "U+FDFA": lambda n: fill("\ufdfa", n),
        "U+0344": lambda n: fill("\u0344", n),
        "U+1F82": lambda n: fill("\u1f82", n),
        "U+FB2C": lambda n: fill("\ufb2c", n),
        "U+1D160": lambda n: fill("\U0001d160", n),
        "U+2ADC": lambda n: fill("\u2adc", n),
        "a, marks 230": lambda n: "a" + fill("\u0301", n - 1),
        "a, marks 220 then 230": lambda n: "a" + fill("\u0316\u0301", n - 1),
        "a, marks 230 then 220": lambda n: "a" + fill("\u0301\u0316", n - 1),
        "a, marks of falling class": lambda n: "a" + fill("\u0345\u0301\u0316\u0323", n - 1),
        "U+1F82, 30 of U+0344": lambda n: fill("\u1f82" + "\u0344" * 30, n),
        "a, two blocks of marks": lambda n: (
            "a" + fill("\u0345", (n - 1) // 2) + fill("\u0316", (n - 1) // 2)
        ),
        "U+16127": lambda n: fill("\U00016127", n),
        "Hangul V": lambda n: fill("\u1161", n),
        "Hangul T": lambda n: fill("\u11a8", n),
        "Hangul LVT": lambda n: fill("\uac01", n),
        "U+0B3E": lambda n: fill("\u0b3e", n),
        "U+0B47 U+0B3E": lambda n: fill("\u0b47\u0b3e", n),
        "U+0F81": lambda n: fill("\u0f81", n),
        "a, soft hyphens": lambda n: fill("\u00ad", n),
        "a, joiners": lambda n: fill("\u200c", n),
        "joiners among letters": lambda n: fill("a\u200c", n),
        "arabic with joiners": lambda n: fill("\u0628\u200c", n),
        "arabic with joiners and marks": lambda n: fill("\u0628\u064e\u200c\u064e", n),
        "arabic joiner, long marks": lambda n: (
            "\u0628" + fill("\u064e", n // 2) + "\u200c" + fill("\u064e", n // 2 - 8) + "\u0628"
        ),
        "viramas then a joiner": lambda n: "\u0915" + fill("\u094d", n - 8) + "\u200c\u0915",
        "viramas and joiners": lambda n: "\u0915" + fill("\u094d\u200d", n - 4),
        "letters, viramas, joiners": lambda n: fill("\u0915\u094d\u200c", n),
        "marks then joiner, repeated": lambda n: fill("\u0915" + "\u094d" * 12 + "\u200c", n),
        "lone surrogates": lambda n: fill("\ud800", n),
        "whole pairs": lambda n: fill("\U00010000", n),
        "confusable long": lambda n: fill("\ufdfb", n),
        "mixed scripts": lambda n: fill("a\u0430\u03b1\u4e00\u3042\u0e01", n),
        "spaces": lambda n: fill(" ", n),
    }


def _entry_points() -> dict[str, Callable[[str], object]]:
    default = IdentifierFormat(profile=IdentifierProfile(), max_length=2048)
    folding = IdentifierFormat(
        profile=IdentifierProfile(normalization="NFKC_CASEFOLD", continue_base="ID"),
        max_length=2048,
    )
    compat = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC"), max_length=2048)
    long_nfd = IdentifierFormat(
        profile=IdentifierProfile(start_base="ID", continue_base="ID", normalization="NFD"),
        max_length=2048,
    )
    profile = IdentifierProfile(continue_base="ID", medial="-")
    latest = Unicode.runtime()
    old = Unicode.of("15.0")

    def joiners(text: str) -> bool:
        return any(joiner_permitted(text, at) for at, ch in enumerate(text) if ch in "\u200c\u200d")

    return {
        "normalize NFC": lambda t: normalize("NFC", t),
        "normalize NFD": lambda t: normalize("NFD", t),
        "normalize NFKC": lambda t: normalize("NFKC", t),
        "normalize NFKD": lambda t: normalize("NFKD", t),
        "normalize NFKC_CASEFOLD": lambda t: normalize("NFKC_CASEFOLD", t),
        "is_valid, default": default.is_valid,
        "is_valid, NFKC_CASEFOLD": folding.is_valid,
        "is_valid, NFKC": compat.is_valid,
        "is_valid, ID and NFD": long_nfd.is_valid,
        "violation": profile.violation,
        "identifier_end": lambda t: profile.identifier_end(t, 0),
        "skeleton": lambda t: (latest.skeleton(t), old.skeleton(t)),
        "restriction_level": latest.restriction_level,
        "restricted_character": lambda t: latest.restricted_character(t, profile),
        "scripts": latest.scripts,
        "joiner_permitted": joiners,
    }


def _time(call: Callable[[str], object], text: str, repeats: int) -> float:
    best = float("inf")
    for _ in range(repeats):
        started = time.perf_counter_ns()
        call(text)
        best = min(best, float(time.perf_counter_ns() - started))
    return best


def _peak(call: Callable[[str], object], text: str) -> int:
    call(text)  # the tables that a call makes once, when it is first asked, are not its own
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        call(text)
        return tracemalloc.get_traced_memory()[1] - before
    finally:
        tracemalloc.stop()


def _host_sorts_in_quadratic_time() -> bool:
    """Whether the host's own ``unicodedata.normalize`` is quadratic for two blocks of marks."""
    make = _shapes()["a, two blocks of marks"]

    def call(text: str) -> object:
        return unicodedata.normalize("NFD", text)

    small = _time(call, make(BUDGETS[0]), 5)
    large = _time(call, make(BUDGETS[1]), 5)
    return large / max(small, 1000.0) > 8 * SLACK


_FORMS = ("NONE", "ASCII_CASEFOLD", "NFC", "NFD", "NFKC", "NFKD", "NFKC_CASEFOLD")


def _descending_marks(classes: int) -> str:
    """A letter and ``CEILING - 1`` marks in runs of one class each, from the highest class down."""
    marks: dict[int, str] = {}
    for code_point in range(0x300, 0x1_0000):
        character = chr(code_point)
        combining = unicodedata.combining(character)
        # One mark of each class that every host from Unicode 15.0 knows.
        if combining and unicodedata.category(character) == "Mn" and combining not in marks:
            marks[combining] = character
    ordered = [marks[key] for key in sorted(marks, reverse=True)][:classes]
    assert len(ordered) == classes, classes
    each, extra = divmod(CEILING - 1, classes)
    runs = [mark * (each + (1 if index < extra else 0)) for index, mark in enumerate(ordered)]
    return "a" + "".join(runs)


def ceiling(argv: list[str]) -> int:
    """Times a format of each form on the worst text of the input ceiling, the best of many runs."""
    repeats = 3 if "--quick" in argv else 50
    texts = {
        "U+1F82, then 30 of U+0344, repeated": ("\u1f82" + "\u0344" * 30) * (CEILING // 31 + 1),
        "U+FDFA, repeated": "\ufdfa" * CEILING,
        "U+1D160, repeated": "\U0001d160" * CEILING,
        "a, then marks of 24 classes, descending": _descending_marks(24),
        "ASCII": "a" * CEILING,
    }
    texts = {name: text[:CEILING] for name, text in texts.items()}
    assert all(len(text) == CEILING for text in texts.values())
    print(f"Python {sys.version.split()[0]}, Unicode {unicodedata.unidata_version}")
    print(f"a format, in ms, best of {repeats}, of a text of {CEILING} code points\n")
    print(f"{'text':42}" + "".join(f"{form:>16}" for form in _FORMS))
    for name, text in texts.items():
        cells = []
        for form in _FORMS:
            fmt = IdentifierFormat(
                profile=IdentifierProfile(normalization=form),  # type: ignore[arg-type]
                max_length=2048,
            )
            try:
                fmt.read_identifier(text)
            except IdentifierLimitError:
                limited = True
            except IdentifierParserError:
                limited = False
            else:
                raise AssertionError("no text is over the ceiling, and none reads")
            assert limited == name.startswith("a, then marks")
            cells.append(_time(fmt.is_valid, text, repeats) / 1e6)
        print(f"{name:42}" + "".join(f"{cell:16.2f}" for cell in cells))
    return 0


def main(argv: list[str]) -> int:
    if "--ceiling" in argv:
        return ceiling(argv)
    memory_only = "--memory" in argv
    repeats = 1 if "--quick" in argv else 5
    shapes = _shapes()
    parsed = _shapes(points=True)
    failures: list[str] = []
    seen: dict[tuple[str, str, int], float] = {}
    bases: dict[int, float] = {}
    sorts_badly = False if memory_only else _host_sorts_in_quadratic_time()
    print(f"Python {sys.version.split()[0]}, Unicode {unicodedata.unidata_version}")
    if sorts_badly:
        print("the host's unicodedata.normalize is quadratic for a run of marks")
    for budget in (*BUDGETS, CEILING):
        if budget == CEILING:
            print(f"\ntexts of a format of {budget} code points, the input ceiling, formats alone")
        else:
            print(
                f"\ntexts of at most {budget} bytes of UTF-8, and of a format {budget} code points"
            )
        print(f"{len(shapes)} shapes\n")
        if memory_only:
            print(f"{'entry point':26} {'dearest text':32} {'memory':>9} {'x text':>7}")
        else:
            print(
                f"{'entry point':26} {'dearest text':32} {'time':>9} {'x read':>7}"
                f" {'memory':>9} {'x text':>7}"
            )
        reading = _entry_points()["is_valid, default"]
        base_text = shapes["a"](budget)
        base = 1.0 if memory_only else max(_time(reading, base_text, repeats), 1.0)
        if budget == CEILING:
            # A text of `a` of that length is refused only after its form, for its value's
            # length, so it is no measure: the base is the read of 2048 taken four times.
            base = bases[BUDGETS[1]] * (CEILING / BUDGETS[1])
        bases[budget] = base
        for name, call in _entry_points().items():
            if budget == CEILING and not name.startswith("is_valid"):
                continue  # the ceiling is a format's: no other entry point has one
            tried: list[tuple[float, float, str, float, int]] = []
            # A format reads what its limit admits, in code points, and the rest of the entry points
            # are given as many bytes.
            for shape, make in (parsed if name.startswith("is_valid") else shapes).items():
                text = make(budget)
                size = len(text.encode("utf-8", "surrogatepass"))
                if name.startswith("is_valid"):
                    text = text[:budget]  # a text over the budget is refused for its length
                else:
                    while size > budget:  # a text over the budget is refused before any work
                        text = text[:-1]
                        size = len(text.encode("utf-8", "surrogatepass"))
                size = len(text.encode("utf-8", "surrogatepass"))
                spent = 0.0 if memory_only else _time(call, text, repeats)
                peak = _peak(call, text)
                seen[(name, shape, budget)] = spent
                tried.append((spent / base, peak / size, shape, spent, size))
            slow = max(tried, key=lambda row: row[0])
            heavy = max(tried, key=lambda row: row[1])
            assert all(row[0] <= slow[0] and row[1] <= heavy[1] for row in tried)
            for label, row in (("time", slow), ("memory", heavy)):
                if memory_only and label == "time":
                    continue
                ratio, memory, shape, spent, size = row
                if memory_only:
                    print(f"{name:26} {shape:32} {memory * size / 1024:7.1f}KB {memory:6.1f}x")
                    continue
                print(
                    f"{name:26} {shape:32} {spent / 1000:7.1f}us {ratio:6.1f}x"
                    f" {memory * size / 1024:7.1f}KB {memory:6.1f}x   ({label})"
                )
            time_ceiling, memory_ceiling = CEILINGS[name]
            if not memory_only and slow[0] > time_ceiling * SLACK:
                failures.append(
                    f"{name} at {budget}: {slow[2]} takes {slow[0]:.1f}x, past {time_ceiling}"
                )
            if heavy[1] > memory_ceiling:
                failures.append(
                    f"{name} at {budget}: {heavy[2]} holds {heavy[1]:.1f}x, past {memory_ceiling}"
                )
    if not memory_only:
        print("\ngrowth from 256 to 2048 of the dearest shape with itself, 8 where linear\n")
        for name in CEILINGS:
            worst = max(
                shapes,
                key=lambda shape, name=name: (
                    seen[(name, shape, BUDGETS[1])] / max(seen[(name, shape, BUDGETS[0])], 1000.0)
                ),
            )
            growth = seen[(name, worst, BUDGETS[1])] / max(seen[(name, worst, BUDGETS[0])], 1000.0)
            print(f"{name:26} {growth:6.1f}x  {worst}")
            allowed = 128.0 if sorts_badly and name in NORMALIZING else 8 * SLACK
            if growth > allowed:
                failures.append(f"{name}, {worst}, grows {growth:.1f}x from 256 to 2048")
        print(f"\ngrowth from 2048 to {CEILING} of a format's dearest shape, 4 where linear\n")
        for name in (name for name in CEILINGS if name.startswith("is_valid")):
            worst = max(
                shapes,
                key=lambda shape, name=name: (
                    seen[(name, shape, CEILING)] / max(seen[(name, shape, BUDGETS[1])], 1000.0)
                ),
            )
            growth = seen[(name, worst, CEILING)] / max(seen[(name, worst, BUDGETS[1])], 1000.0)
            print(f"{name:26} {growth:6.1f}x  {worst}")
            if growth > 4 * SLACK:
                failures.append(f"{name}, {worst}, grows {growth:.1f}x from 2048 to {CEILING}")
    for failure in failures:
        print("FAILED:", failure)
    print("\nevery ceiling holds" if not failures else f"\n{len(failures)} ceilings do not hold")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
