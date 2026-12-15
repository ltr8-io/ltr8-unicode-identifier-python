"""
The parser of identifiers. It judges a text in the contract's order and refuses for the first
thing wrong: the length in code points, a lone surrogate, and then the value that the profile's
form makes of the text, as ``IdentifierProfile.violation`` judges one. A refusal is made where it
is raised and held by no name, since a frame that names it is a cycle for the collector.
"""

import re
import sys
from typing import Any, Final, NamedTuple, final

from ltr8.unicode_units import is_longer_than_code_points, is_shorter_than_code_points

from ._errors import IdentifierConstraintError, IdentifierSyntaxError
from ._forms import apply
from ._profile import IdentifierProfile, judge
from ._text import position
from ._types import Constraint, Rule

DEFAULT_MAX_LENGTH: Final = 256
UPPER_BOUND: Final = 2048

# A lone surrogate is the only character that no UTF-8 encodes.
_SURROGATE = re.compile("[\\ud800-\\udfff]")


class _Syntax(NamedTuple):
    rule: Rule
    where: int
    in_value: bool


class _Constraint(NamedTuple):
    constraint: Constraint
    limit: int


def _no_subclass(cls: type) -> None:
    raise TypeError(f"a {cls.__name__} cannot be subclassed")


def _whole(name: str, given: object) -> int | None:
    if given is None:
        return None
    return position(given, name)


def _lengths(min_length: object, max_length: object) -> tuple[int, int]:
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


@final
class IdentifierParser:
    """
    Reads a text to the identifier it is under a profile, or refuses it.

    A parser puts the text in the profile's form and judges what that makes. It answers the value,
    which is the text itself where the text is in the form already, and refuses a text that is no
    identifier with an ``IdentifierSyntaxError``, or that is of a length it declines with an
    ``IdentifierConstraintError``. That a text reads does not say that the text is an identifier as
    it stands: ``violation`` of the profile refuses ``E`` and U+0301 in two code points under a
    profile in NFC, and a parser of that profile reads it. A caller who compares or keeps a name
    keeps the value, never the text.

    The length is the text's in code points, as the text is given and before its form is applied,
    and is asked before any character is read: a character is one whatever its octets, and so is a
    lone surrogate. ltr8-unicode-units counts it. A text reads in time and memory that are linear
    in it, up to the default maximum of 256 code points or the 2,048 that the option may raise it
    to, but for the host's own
    ``unicodedata.normalize``: on CPython 3.12.0, 3.13.0 and 3.14.0 it is quadratic in a run of
    marks, and in U+0F81, and a parser whose form normalizes takes up to 64 times as long for a
    text 8 times as long. The length limit bounds that, and the README says what it costs.

    It is immutable, so it may be shared between threads. Two parsers made of the same options,
    once resolved, are equal, and equal parsers answer every text alike: ``max_length=256`` and
    none make one parser, and so do ``min_length=0`` and none. Every option is by keyword.

    Args:
        profile: The ``IdentifierProfile`` whose identifiers it reads.
        min_length: The least code points of a text, 0 where it is none.
        max_length: The most, 256 where it is none, and 2,048 at the most.

    Raises:
        TypeError: if the profile is no ``IdentifierProfile`` or a length is no ``int``.
        ValueError: if ``min_length`` is below 0, ``max_length`` is below 1 or above 2,048, or
            ``min_length`` is above ``max_length``, set or by default.
    """

    __slots__ = ("_max", "_min", "_profile")

    _profile: IdentifierProfile
    _min: int
    _max: int

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        profile: IdentifierProfile,
        *,
        min_length: int | None = None,
        max_length: int | None = None,
    ) -> None:
        if type(profile) is not IdentifierProfile:
            raise TypeError(f"profile must be an IdentifierProfile, not {type(profile).__name__}")
        least, most = _lengths(min_length, max_length)
        object.__setattr__(self, "_profile", profile)
        object.__setattr__(self, "_min", least)
        object.__setattr__(self, "_max", most)

    @property
    def profile(self) -> IdentifierProfile:
        """The profile whose identifiers it reads."""
        return self._profile

    @property
    def min_length(self) -> int:
        """The least code points of a text, 0 where none was set."""
        return self._min

    @property
    def max_length(self) -> int:
        """The most code points of a text, 256 where none was set."""
        return self._max

    def _read(self, text: str, pos: int, endpos: int) -> str | _Syntax | _Constraint:
        """The value that ``text[pos:endpos]`` reads to, or why it does not."""
        if not isinstance(text, str):
            raise TypeError(f"the text must be a str, not {type(text).__name__}")
        # By ``str``'s own method, which a subclass cannot override.
        size = str.__len__(text)
        start = min(max(position(pos, "pos"), 0), size)
        end = max(min(position(endpos, "endpos"), size), start)
        # The range's code points, a lone surrogate one, as ltr8-unicode-units counts them.
        if is_shorter_than_code_points(text, self._min, start, end):
            return _Constraint("MIN_LENGTH", self._min)
        if is_longer_than_code_points(text, self._max, start, end):
            return _Constraint("MAX_LENGTH", self._max)
        # No more than 2,048 code points are copied, and a plain ``str`` is made of a subclass.
        part = str.__getitem__(text, slice(start, end))
        found = _SURROGATE.search(part)
        if found is not None:
            at = start + found.start()
            return _Syntax(
                "NOT_START_CHARACTER" if at == start else "NOT_IDENTIFIER_CHARACTER", at, False
            )
        value = apply(self._profile._form, part)
        changed = value != part
        fault = judge(self._profile, value, False)
        if fault is None:
            return value
        rule, index = fault
        if index is None:
            # An empty value: where a character that starts an identifier is wanted.
            return _Syntax(rule, 0 if changed else start, changed)
        return _Syntax(rule, index if changed else start + index, changed)

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> str:
        """
        The identifier the text is: what the profile's form makes of it, which is the text itself
        where it is in the form already.

        ``pos`` and ``endpos`` read a part of a larger text as ``re.Pattern.match`` does, and the
        length asked is the part's. An index of a refusal that holds no value is into the whole
        text.

        Raises:
            IdentifierConstraintError: if the length is below ``min_length`` or above
                ``max_length``.
            IdentifierSyntaxError: if the text is no identifier: a lone surrogate, or what
                ``violation`` finds of the value.
            TypeError: if the text is no ``str`` or a position no ``int``.
        """
        result = self._read(text, pos, endpos)
        if isinstance(result, str):
            return result
        raise _error(result)

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> str | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        result = self._read(text, pos, endpos)
        return result if isinstance(result, str) else None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return isinstance(self._read(text, pos, endpos), str)

    def refusal(
        self, text: str, /, pos: int = 0, endpos: int = sys.maxsize
    ) -> IdentifierSyntaxError | IdentifierConstraintError | None:
        """
        The refusal that ``parse`` would raise, answered and not raised, or None where the text
        reads. It holds what the raised one does, and no more.
        """
        result = self._read(text, pos, endpos)
        return None if isinstance(result, str) else _error(result)

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {"profile": self._profile}
        if self._min != 0:
            given["min_length"] = self._min
        if self._max != DEFAULT_MAX_LENGTH:
            given["max_length"] = self._max
        return given

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, IdentifierParser):
            return NotImplemented
        return (self._profile, self._min, self._max) == (other._profile, other._min, other._max)

    def __hash__(self) -> int:
        return hash((IdentifierParser, self._profile, self._min, self._max))

    def __repr__(self) -> str:
        return "IdentifierParser(" + ", ".join(f"{k}={v!r}" for k, v in self._given().items()) + ")"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an IdentifierParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an IdentifierParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _parser, (self._profile, self._min, self._max)


def _parser(profile: IdentifierProfile, min_length: int, max_length: int) -> IdentifierParser:
    """A parser made again from its options, by the constructor that judges them."""
    return IdentifierParser(profile, min_length=min_length, max_length=max_length)


def _error(result: _Syntax | _Constraint) -> IdentifierSyntaxError | IdentifierConstraintError:
    if isinstance(result, _Syntax):
        return IdentifierSyntaxError(result.rule, result.where, result.in_value)
    return IdentifierConstraintError(result.constraint, result.limit)
