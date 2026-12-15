"""
Reads the tables that ``scripts/generate_tables.py`` writes: a text of ranges in hexadecimal, each
``first-last`` or ``first`` alone, sorted and apart. A table is read once, when it is first asked.
"""

from bisect import bisect_right
from collections.abc import Iterator


class RangeSet:
    """A set of code points, held as the ranges that the table gives."""

    __slots__ = ("_ends", "_starts")

    def __init__(self, text: str) -> None:
        starts: list[int] = []
        ends: list[int] = []
        for word in text.split():
            first, _, last = word.partition("-")
            starts.append(int(first, 16))
            ends.append(int(last or first, 16))
        self._starts = tuple(starts)
        self._ends = tuple(ends)

    def __contains__(self, code_point: int) -> bool:
        at = bisect_right(self._starts, code_point) - 1
        return at >= 0 and code_point <= self._ends[at]

    def ranges(self) -> Iterator[tuple[int, int]]:
        return zip(self._starts, self._ends, strict=True)

    def code_points(self) -> Iterator[int]:
        for first, last in self.ranges():
            yield from range(first, last + 1)


class RangeMap:
    """A value for each code point of its ranges, in the same way: ``first-last=value``."""

    __slots__ = ("_ends", "_starts", "_values")

    def __init__(self, text: str) -> None:
        starts: list[int] = []
        ends: list[int] = []
        values: list[str] = []
        for word in text.split():
            span, _, value = word.partition("=")
            first, _, last = span.partition("-")
            starts.append(int(first, 16))
            ends.append(int(last or first, 16))
            values.append(value)
        self._starts = tuple(starts)
        self._ends = tuple(ends)
        self._values = tuple(values)

    def get(self, code_point: int) -> str | None:
        at = bisect_right(self._starts, code_point) - 1
        if at >= 0 and code_point <= self._ends[at]:
            return self._values[at]
        return None

    def entries(self) -> Iterator[tuple[int, int, str]]:
        return zip(self._starts, self._ends, self._values, strict=True)
