#!/usr/bin/env python3
"""
Searches for the dearest text of each entry point, and states what it costs.

For each entry point it tries a list of shapes of text, each made as long as a budget of UTF-8
bytes allows: the default length of a parser, 256, and its upper bound, 2048. It times each text,
measures the peak memory that the call allocates, and prints the dearest of each entry point with
its time as a multiple of what the default parser takes to read a text of ``a`` of the same length,
and its peak memory as a multiple of the text's own bytes. It asserts that what it prints is the
dearest it tried, and that the ceilings of CEILINGS, which the README states, hold. It exits 1 where
one does not.

    python scripts/measure.py            the table, and the assertions
    python scripts/measure.py --quick    one run of each, for a check that it still runs

A call that is quadratic in a text shows in the growth of its dearest time from 256 bytes to 2048,
which is 8 for a call that is linear, and is asserted to be no more than 8 times the slack, or for
the calls that CPython 3.12.0 makes in quadratic time, 128. Time is
the least of a few runs, on the machine that runs it, so a ceiling is a multiple and not a
duration. The shapes were chosen where a form expands (U+FDFA is eighteen characters in NFKC), where
it sorts (a run of marks), and where a rule looks around a character (a joiner among marks).
"""

import sys
import time
import tracemalloc
import unicodedata
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ltr8.unicode_identifier import (
    IdentifierParser,
    IdentifierProfile,
    Unicode,
    joiner_permitted,
    normalize,
)

BUDGETS = (256, 2048)
# What the README states: the dearest text of an entry point costs at most this many times in time
# what the default parser takes to read a text of `a` of the same length, and at most this many
# times the text's bytes in peak memory.
CEILINGS: dict[str, tuple[float, float]] = {
    "normalize NFC": (8.0, 10.0),
    "normalize NFD": (8.0, 12.0),
    "normalize NFKC": (6.0, 40.0),
    "normalize NFKD": (8.0, 40.0),
    "normalize NFKC_CASEFOLD": (6.0, 20.0),
    "parse, default": (8.0, 10.0),
    "parse, NFKC_CASEFOLD": (8.0, 20.0),
    "parse, NFKC": (8.0, 40.0),
    "parse, ID and NFD": (8.0, 12.0),
    "violation": (8.0, 10.0),
    "identifier_end": (6.0, 2.0),
    "skeleton": (24.0, 28.0),
    "restriction_level": (4.0, 24.0),
    "restricted_character": (4.0, 4.0),
    "scripts": (4.0, 16.0),
    "joiner_permitted": (6.0, 10.0),
}
# A call is linear where it grows 8 times for a text 8 times as long. CPython 3.12.0 puts the marks
# of a text in order in quadratic time, which 64 times is, so the calls that make a form by the host
# are allowed twice that. Later patches of 3.12, and 3.13 to 3.15, are linear.
QUADRATIC_ON_3_12_0 = ("normalize NFC", "normalize NFD", "normalize NFKD", "skeleton")
SLACK = 3.0  # a run on a busy machine may be slower than the quiet one that set the ceilings


def _fill(unit: str, budget: int) -> str:
    return unit * max(1, budget // len(unit.encode("utf-8", "surrogatepass")))


def _shapes() -> dict[str, Callable[[int], str]]:
    return {
        "a": lambda n: _fill("a", n),
        "e acute, composed": lambda n: _fill("\u00e9", n),
        "e and acute": lambda n: _fill("e\u0301", n),
        "U+FDFA": lambda n: _fill("\ufdfa", n),
        "U+0344": lambda n: _fill("\u0344", n),
        "U+1F82": lambda n: _fill("\u1f82", n),
        "U+FB2C": lambda n: _fill("\ufb2c", n),
        "U+1D160": lambda n: _fill("\U0001d160", n),
        "U+2ADC": lambda n: _fill("\u2adc", n),
        "a, marks 230": lambda n: "a" + _fill("\u0301", n - 1),
        "a, marks 220 then 230": lambda n: "a" + _fill("\u0316\u0301", n - 1),
        "a, marks 230 then 220": lambda n: "a" + _fill("\u0301\u0316", n - 1),
        "a, marks of falling class": lambda n: "a" + _fill("\u0345\u0301\u0316\u0323", n - 1),
        "a, soft hyphens": lambda n: _fill("\u00ad", n),
        "a, joiners": lambda n: _fill("\u200c", n),
        "joiners among letters": lambda n: _fill("a\u200c", n),
        "arabic with joiners": lambda n: _fill("\u0628\u200c", n),
        "arabic with joiners and marks": lambda n: _fill("\u0628\u064e\u200c\u064e", n),
        "arabic joiner, long marks": lambda n: (
            "\u0628" + _fill("\u064e", n // 2) + "\u200c" + _fill("\u064e", n // 2 - 8) + "\u0628"
        ),
        "viramas then a joiner": lambda n: "\u0915" + _fill("\u094d", n - 8) + "\u200c\u0915",
        "viramas and joiners": lambda n: "\u0915" + _fill("\u094d\u200d", n - 4),
        "letters, viramas, joiners": lambda n: _fill("\u0915\u094d\u200c", n),
        "marks then joiner, repeated": lambda n: _fill("\u0915" + "\u094d" * 12 + "\u200c", n),
        "lone surrogates": lambda n: _fill("\ud800", n),
        "whole pairs": lambda n: _fill("\U00010000", n),
        "confusable long": lambda n: _fill("\ufdfb", n),
        "mixed scripts": lambda n: _fill("a\u0430\u03b1\u4e00\u3042\u0e01", n),
        "spaces": lambda n: _fill(" ", n),
    }


def _entry_points() -> dict[str, Callable[[str], object]]:
    default = IdentifierParser(IdentifierProfile(), max_length=2048)
    folding = IdentifierParser(
        IdentifierProfile(normalization="NFKC_CASEFOLD", continue_base="ID"), max_length=2048
    )
    compat = IdentifierParser(IdentifierProfile(normalization="NFKC"), max_length=2048)
    long_nfd = IdentifierParser(
        IdentifierProfile(start_base="ID", continue_base="ID", normalization="NFD"), max_length=2048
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
        "parse, default": default.refusal,
        "parse, NFKC_CASEFOLD": folding.refusal,
        "parse, NFKC": compat.refusal,
        "parse, ID and NFD": long_nfd.refusal,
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
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        call(text)
        return tracemalloc.get_traced_memory()[1] - before
    finally:
        tracemalloc.stop()


def main(argv: list[str]) -> int:
    repeats = 1 if "--quick" in argv else 5
    shapes = _shapes()
    failures: list[str] = []
    dearest: dict[tuple[str, int], float] = {}
    print(f"Python {sys.version.split()[0]}, Unicode {unicodedata.unidata_version}")
    for budget in BUDGETS:
        print(f"\ntexts of at most {budget} bytes of UTF-8, {len(shapes)} shapes\n")
        print(
            f"{'entry point':26} {'dearest text':32} {'time':>9} {'x read':>7}"
            f" {'memory':>9} {'x text':>7}"
        )
        reading = _entry_points()["parse, default"]
        base_text = shapes["a"](budget)
        base = max(_time(reading, base_text, repeats), 1.0)
        for name, call in _entry_points().items():
            tried: list[tuple[float, float, str, float, int]] = []
            for shape, make in shapes.items():
                text = make(budget)
                size = len(text.encode("utf-8", "surrogatepass"))
                while size > budget:  # a text over the budget is refused before any work is done
                    text = text[:-1]
                    size = len(text.encode("utf-8", "surrogatepass"))
                spent = _time(call, text, repeats)
                peak = _peak(call, text)
                tried.append((spent / base, peak / size, shape, spent, size))
            slow = max(tried, key=lambda row: row[0])
            heavy = max(tried, key=lambda row: row[1])
            assert all(row[0] <= slow[0] and row[1] <= heavy[1] for row in tried)
            for label, row in (("time", slow), ("memory", heavy)):
                ratio, memory, shape, spent, size = row
                print(
                    f"{name:26} {shape:32} {spent / 1000:7.1f}us {ratio:6.1f}x"
                    f" {memory * size / 1024:7.1f}KB {memory:6.1f}x   ({label})"
                )
            dearest[(name, budget)] = slow[3]
            time_ceiling, memory_ceiling = CEILINGS[name]
            if slow[0] > time_ceiling * SLACK:
                failures.append(
                    f"{name} at {budget}: {slow[2]} takes {slow[0]:.1f}x, past {time_ceiling}"
                )
            if heavy[1] > memory_ceiling:
                failures.append(
                    f"{name} at {budget}: {heavy[2]} holds {heavy[1]:.1f}x, past {memory_ceiling}"
                )
    print("\ngrowth of the dearest time from 256 bytes to 2048, which is 8 where it is linear\n")
    for name in CEILINGS:
        growth = dearest[(name, BUDGETS[1])] / dearest[(name, BUDGETS[0])]
        print(f"{name:26} {growth:5.1f}x")
        allowed = 128.0 if name in QUADRATIC_ON_3_12_0 else 8 * SLACK
        if growth > allowed:
            failures.append(f"{name} grows {growth:.1f}x from 256 bytes to 2048, past {allowed}")
    for failure in failures:
        print("FAILED:", failure)
    print("\nevery ceiling holds" if not failures else f"\n{len(failures)} ceilings do not hold")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
