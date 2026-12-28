"""
The read of an identifier. It judges a text in the contract's order and answers the value, or the
first thing wrong as a fault: the text's length against the input ceiling, a lone surrogate, the
marks in a row of the text as it is written, the length of the value that the profile's form makes
of the text, and then that value, as ``IdentifierProfile.violation`` judges one. It raises no
refusal, so that a quiet read and a check make no exception.
"""

import re
import unicodedata
from typing import Final, NamedTuple, TypeAlias, cast

from ltr8.unicode_units import is_longer_than_code_points, is_shorter_than_code_points

from . import _properties
from ._forms import apply
from ._profile import IdentifierProfile, judge
from ._text import position
from ._types import Constraint, Limit, Rule
from ._written import written_index

DEFAULT_MAX_LENGTH: Final = 256
UPPER_BOUND: Final = 2048
# The most code points of a text, counted before its form: a limit, which no option moves. It guards
# the cost of the form.
INPUT_CEILING: Final = 8192
# The most marks in a row of a text, as it is written: a limit, which no option moves, and the
# figure of UAX #15's Stream-Safe Text Format. It guards the reordering that a form does.
MARKS_BOUND: Final = 30

# A lone surrogate is the only character that no UTF-8 encodes.
_SURROGATE = re.compile("[\\ud800-\\udfff]")


class SyntaxFault(NamedTuple):
    """
    Why a text is no identifier: the rule, the index into the whole text, and, where the form
    changed the range, the value it made and the index of the character refused in it.
    """

    rule: Rule
    where: int
    value: str | None
    value_index: int | None


class LengthFault(NamedTuple):
    """Why the value's length is declined: the bound broken, the value's length, the bound."""

    constraint: Constraint
    size: int
    bound: int


class LimitFault(NamedTuple):
    """Why a text is past a limit no option moves: the limit, its figure, and where."""

    limit: Limit
    bound: int
    where: int


Fault: TypeAlias = SyntaxFault | LengthFault | LimitFault


_MARK_CATEGORIES = frozenset({"Mn", "Mc", "Me"})
# A text of characters below U+0300, which holds no mark, is found by one pass in the regex engine.
_ABOVE_LATIN = re.compile("[\u0300-\U0010ffff]")


def _long_run(part: str) -> int | None:
    """
    The index in ``part`` of the first mark of the first run of more than 30 marks, or None.

    A mark is a character of category ``Mn``, ``Mc`` or ``Me`` by the host's Unicode, or U+FF9E or
    U+FF9F. A ``Default_Ignorable_Code_Point`` that is no mark neither counts nor ends a run, and
    anything else ends it. The text is read once, from the left.
    """
    if part.isascii() or _ABOVE_LATIN.search(part) is None:
        return None  # no mark is below U+0300, and U+00AD is the only default ignorable there
    run = 0
    first = 0
    for index, character in enumerate(part):
        if character < "\u0300" and character != "\u00ad":
            run = 0
        elif unicodedata.category(character) in _MARK_CATEGORIES or character in "\uff9e\uff9f":
            if run == 0:
                first = index
            run += 1
            if run > MARKS_BOUND:
                return first
        elif not _properties.default_ignorable(character):
            run = 0
    return None


def lengths(min_length: object, max_length: object) -> tuple[int, int]:
    """The least and the most, each at what unset is, once the options are judged."""
    least = _whole("min_length", min_length)
    most = _whole("max_length", max_length)
    if least is not None and least < 0:
        raise ValueError("min_length is below 0")
    if most is not None and most < 1:
        raise ValueError("max_length is below 1")
    if most is not None and most > UPPER_BOUND:
        raise ValueError(f"max_length is above {UPPER_BOUND}, the upper bound")
    resolved = DEFAULT_MAX_LENGTH if most is None else most
    if least is not None and least > resolved:
        raise ValueError("min_length is above max_length, set or by default")
    return 0 if least is None else least, resolved


def _whole(name: str, given: object) -> int | None:
    if given is None:
        return None
    return position(given, name)


def span(text: object, pos: int, endpos: int) -> tuple[int, int]:
    """The range ``pos`` and ``endpos`` give, held to the text as ``re`` holds them."""
    # Of its type, and not by ``isinstance``, which asks ``__class__`` of an object that is no
    # ``str``: such an object may say it is one.
    if not issubclass(type(text), str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    # By ``str``'s own method, which a subclass cannot override.
    size = str.__len__(cast(str, text))
    start = min(max(position(pos, "pos"), 0), size)
    return start, max(min(position(endpos, "endpos"), size), start)


def read(
    profile: IdentifierProfile, least: int, most: int, text: str, start: int, end: int
) -> str | Fault:
    """The value that ``text[start:end]`` reads to, or the fault that refuses it."""
    # The range's code points, a lone surrogate one, as ltr8-unicode-units counts them. A text
    # past the ceiling is refused as it is given, before it is copied or any form asks of it.
    if is_longer_than_code_points(text, INPUT_CEILING, start, end):
        return LimitFault("INPUT_LENGTH", INPUT_CEILING, start + INPUT_CEILING)
    # No more than 8,192 code points are copied, and a plain ``str`` is made of a subclass.
    part = str.__getitem__(text, slice(start, end))
    found = _SURROGATE.search(part)
    if found is not None:
        at = start + found.start()
        rule: Rule = "NOT_START_CHARACTER" if at == start else "NOT_IDENTIFIER_CHARACTER"
        return SyntaxFault(rule, at, None, None)
    # More than 30 marks in a row, as the text is written: judged under every form, before it.
    run = _long_run(part)
    if run is not None:
        return LimitFault("MARKS_IN_A_ROW", MARKS_BOUND, start + run)
    value = apply(profile._form, part)
    # The value's length, which only the form makes known. It is the value and not the text.
    if is_shorter_than_code_points(value, least):
        return LengthFault("MIN_LENGTH", str.__len__(value), least)
    if is_longer_than_code_points(value, most):
        return LengthFault("MAX_LENGTH", str.__len__(value), most)
    changed = value != part
    fault = judge(profile, value, False)
    if fault is None:
        return value
    rule, index = fault
    if index is None:
        # An empty value: where a character that starts an identifier is wanted.
        return (
            SyntaxFault(rule, start, value, 0) if changed else SyntaxFault(rule, start, None, None)
        )
    if not changed:
        return SyntaxFault(rule, start + index, None, None)
    # The character written whose form is the character refused, in the text that was passed.
    at = start + written_index(part, profile._form, value, index)
    return SyntaxFault(rule, at, value, index)
