"""
Where a U+200C or U+200D may stand, by UTS #39 section 3.1.1.1. The text is the caller's to have in
NFC. Every version is judged by the rule A1 that Revisions 33 and earlier give,
``$LJ $T* ZWNJ $T* $RJ``, until ltr8-io/ltr8-unicode-identifier#28 settles which it is under 18.0.
"""

import unicodedata
from collections.abc import Callable

from ._properties import ZWJ, ZWNJ, joining_type, script_of, virama, vowel_dependent
from ._text import plain, position

_COMMON = ("Common", "Inherited")


def _letter(character: str) -> bool:
    return unicodedata.category(character).startswith("L")


def _mark(character: str) -> bool:
    return unicodedata.category(character) == "Mn"


def _moving_mark(character: str) -> bool:
    # $M1: a nonspacing mark whose combining class is not 0.
    return unicodedata.category(character) == "Mn" and unicodedata.combining(character) != 0


def _one_script(text: str, first: int, last: int) -> bool:
    """Whether ``text[first:last]`` is of one script, Common and Inherited aside."""
    found: str | None = None
    for character in text[first:last]:
        script = script_of(character)
        if script in _COMMON:
            continue
        if found is None:
            found = script
        elif found != script:
            return False
    return True


def _transparent(character: str) -> bool:
    return joining_type(character) == "TRANSPARENT"


def _skip(text: str, at: int, kind: Callable[[str], bool]) -> int:
    """The first index from ``at`` of a character that is not of the kind, or the end."""
    end = len(text)
    while at < end and kind(text[at]):
        at += 1
    return at


def _cursive(text: str, joiner: int) -> bool:
    """A1: ``/$LJ $T* ZWNJ $T* $RJ/`` around the joiner. Neither run can split another way."""
    left = joiner - 1
    while left >= 0 and _transparent(text[left]):
        left -= 1
    if left < 0 or joining_type(text[left]) not in ("DUAL_JOINING", "LEFT_JOINING"):
        return False
    right = _skip(text, joiner + 1, _transparent)
    if right >= len(text) or joining_type(text[right]) not in ("DUAL_JOINING", "RIGHT_JOINING"):
        return False
    return _one_script(text, left, right + 1)


def _conjuncts(text: str, joiner: int) -> list[int]:
    """
    Each index where ``$L $M* $V $M1*`` before ``joiner`` can begin. The run of ``$M1`` before the
    joiner, and the character before that run, hold a virama at one place or more, and each place
    has the letter that precedes the marks before it. Those marks are one run, so there are two
    letters at most, found by one walk back each, and not by one for each virama.
    """
    run = joiner - 1
    while run >= 0 and _moving_mark(text[run]):
        run -= 1
    found: list[int] = []
    if any(virama(text[place]) for place in range(run + 1, joiner)):
        found.append(_letter_before(text, run + 1))
    if run >= 0 and virama(text[run]):
        found.append(_letter_before(text, run))
    return [first for index, first in enumerate(found) if first >= 0 and first not in found[:index]]


def _letter_before(text: str, end: int) -> int:
    """The index of the letter that the marks before ``end`` follow, or -1 where there is none."""
    letter = end - 1
    while letter >= 0 and _mark(text[letter]):
        letter -= 1
    return letter if letter >= 0 and _letter(text[letter]) else -1


def permitted(text: str, index: int) -> bool:
    """Whether the joiner at ``index`` of ``text`` stands in a context UTS #39 permits."""
    joiner = text[index]
    if joiner == ZWNJ:
        if _cursive(text, index):
            return True
        right = _skip(text, index + 1, _moving_mark)
        if right >= len(text) or not _letter(text[right]):
            return False
        return any(_one_script(text, first, right + 1) for first in _conjuncts(text, index))
    if joiner == ZWJ:
        following = index + 1
        if following < len(text) and vowel_dependent(text[following]):
            return False
        return any(_one_script(text, first, index + 1) for first in _conjuncts(text, index))
    return False


def joiner_permitted(text: str, index: int, /) -> bool:
    """
    Whether the U+200C or U+200D at ``index`` of ``text`` stands where UTS #39 section 3.1.1.1
    permits it, by the rules A1, A2 and B, each held to one script, Common and Inherited aside. The
    text is the caller's to have in NFC. Any other character at the index is not permitted.

    Raises:
        TypeError: if the text is no ``str`` or the index no ``int``.
        IndexError: if the index is not that of a character of the text.
    """
    value = plain(text)
    at = position(index, "index")
    if not 0 <= at < len(value):
        raise IndexError("the index is not that of a character of the text")
    return permitted(value, at)
