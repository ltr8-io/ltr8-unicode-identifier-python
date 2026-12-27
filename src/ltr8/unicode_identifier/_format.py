"""
The format of identifiers: one immutable object that reads a text as an identifier of one profile,
and writes one, under one set of options. The read answers a fault and raises nothing; this module
turns a fault into what the format's refusal answers, raised outside any ``except`` block.
"""

import sys
from functools import partial
from typing import Any, ClassVar, Protocol, final

from ._errors import IdentifierConstraintError, IdentifierLimitError, IdentifierSyntaxError
from ._profile import IdentifierProfile
from ._read import DEFAULT_MAX_LENGTH, LengthFault, LimitFault, SyntaxFault, lengths, read, span
from ._types import Constraint, Limit, Rule

_END = sys.maxsize
_STANDARD_PROFILE = IdentifierProfile()


class IdentifierValue[T](Protocol):
    """
    What makes a value of the caller's of a text a read admits: handed the text the read was given,
    the range read, and the identifier, the range in the profile's form. It is called once, after
    everything else is judged, and never for a text refused. It may not answer ``None``.
    """

    def __call__(self, text: str, pos: int, endpos: int, identifier: str, /) -> T: ...


def _refusal(name: str, given: object, methods: tuple[str, ...]) -> None:
    for method in methods:
        if not callable(getattr(given, method, None)):
            raise TypeError(f"{name} has no method {method}, which a refusal answers")


@final
class IdentifierFormat:
    """
    Reads a text as an identifier of one profile, and writes one, under one set of options.

    A read puts the text in the profile's form, judges what that makes as
    ``IdentifierProfile.violation`` does, and answers it. ``read`` answers the
    identifier, the value that is kept and compared; ``read_str`` the text as it was given, judged
    as ``read`` judges it; and ``read_value`` what the caller's value function, given
    at the read, makes of the text and the identifier. A refused read raises what the format's
    ``read_refusal`` answers. Beside each is one whose name begins ``try_``, which answers None in
    place of a refusal, and ``is_valid``: neither calls the refusal, nor raises one.

    ``write`` answers a text as it is given, where ``read_str`` reads it, and refuses it, through
    the format's ``write_refusal``, where that read refuses it, for the same reason at the same
    index; ``is_writable`` answers whether it would, of a text or a range of one. An identifier is
    a ``str``, and has no parts, so there is no other write. A form can lengthen a run of marks, so
    an identifier that a read answers can be one that ``write`` refuses as ``MARKS_IN_A_ROW``: the
    library's one exception to the write rule, the owner's choice of 2026-12-16.

    A text is judged in this order, and refused for the first that refuses it: its length against
    the 8,192 code points a format reads, a limit no option moves; a lone surrogate; more than 30
    marks in a row, as the text is written, under every form; the length of the value that the form
    makes, against ``min_length`` and then ``max_length``; and the value, as ``violation`` judges
    it. ``min_length`` and ``max_length`` count the value, in code points.

    It is immutable, and holds its options and its two refusals, so it may be shared between
    threads as freely as its refusals may. Two formats are equal where their options, once
    resolved, and their refusals are. Every option is by keyword.

    Args:
        profile: The ``IdentifierProfile`` whose identifiers it reads, ``IdentifierProfile()``,
            UAX #31's default identifier in NFC, where it is None.
        min_length: The least code points of a value, 0 where it is None.
        max_length: The most, 256 where it is None, and 2,048 at the most.
        read_refusal: What a refused read raises, ``DEFAULT_READ_REFUSAL`` where it is None.
        write_refusal: What a refused write raises, ``DEFAULT_WRITE_REFUSAL`` where it is None.

    Raises:
        TypeError: if the profile is no ``IdentifierProfile``, a length is no ``int``, or a
            refusal lacks a method.
        ValueError: if ``min_length`` is below 0, ``max_length`` is below 1 or above 2,048, or
            ``min_length`` is above ``max_length``, set or by default.
    """

    class ReadRefusal(Protocol):
        """
        What a refused read raises: each method answers the exception, and is handed the very
        text the read was given, the range read, held to the text, and the format, then why. An
        index is into the text, not into the range. No method has a default.
        """

        def syntax(
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "IdentifierFormat",
            rule: Rule,
            index: int,
            value: str | None,
            value_index: int | None,
            /,
        ) -> Exception:
            """
            The text is no identifier of the profile: ``rule`` at ``index``. Where the form
            changed the range, ``value`` is what it made and ``value_index`` the index of the
            character refused in it, 0 for an ``EMPTY`` the form made; otherwise both are None.
            """
            ...

        def length(
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "IdentifierFormat",
            constraint: Constraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The value is ``count`` code points, past the ``bound`` that ``constraint`` names."""
            ...

        def limit(
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "IdentifierFormat",
            limit: Limit,
            bound: int,
            index: int,
            /,
        ) -> Exception:
            """The text passes ``limit``, of the figure ``bound``, at ``index``."""
            ...

    class WriteRefusal(Protocol):
        """
        What a refused write raises: each method answers the exception, where the format's read
        would refuse the text, and is handed the format that refused it. No method has a default.
        """

        def syntax(
            self,
            text: str,
            fmt: "IdentifierFormat",
            rule: Rule,
            index: int,
            value: str | None,
            value_index: int | None,
            /,
        ) -> Exception:
            """As ``ReadRefusal.syntax``, of the whole of the caller's text."""
            ...

        def length(
            self, fmt: "IdentifierFormat", constraint: Constraint, count: int, bound: int, /
        ) -> Exception:
            """As ``ReadRefusal.length``, and handed no text."""
            ...

        def limit(
            self, text: str, fmt: "IdentifierFormat", limit: Limit, bound: int, index: int, /
        ) -> Exception:
            """As ``ReadRefusal.limit``, of the whole of the caller's text."""
            ...

    STANDARD: ClassVar["IdentifierFormat"]
    """The format of no option: UAX #31's default identifier in NFC, of up to 256 code points."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: an ``IdentifierParserError``, holding none of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: what the read's raises for the same text."""

    __slots__ = ("_max", "_min", "_profile", "_read_refusal", "_write_refusal")

    _profile: IdentifierProfile
    _min: int
    _max: int
    _read_refusal: ReadRefusal
    _write_refusal: WriteRefusal

    def __init__(
        self,
        *,
        profile: IdentifierProfile | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        if profile is None:
            profile = _STANDARD_PROFILE
        elif type(profile) is not IdentifierProfile:
            raise TypeError(f"profile must be an IdentifierProfile, not {type(profile).__name__}")
        least, most = lengths(min_length, max_length)
        reading = _READ if read_refusal is None else read_refusal
        writing = _WRITE if write_refusal is None else write_refusal
        _refusal("read_refusal", reading, ("syntax", "length", "limit"))
        _refusal("write_refusal", writing, ("syntax", "length", "limit"))
        setting = object.__setattr__
        setting(self, "_profile", profile)
        setting(self, "_min", least)
        setting(self, "_max", most)
        setting(self, "_read_refusal", reading)
        setting(self, "_write_refusal", writing)

    @property
    def profile(self) -> IdentifierProfile:
        """The profile whose identifiers it reads: the one given, or ``IdentifierProfile()``."""
        return self._profile

    @property
    def min_length(self) -> int:
        """The least code points of a value in force: what was given, or 0."""
        return self._min

    @property
    def max_length(self) -> int:
        """The most code points of a value in force: what was given, or 256."""
        return self._max

    # The reads.

    def read(self, text: str, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The identifier the text, or the range of it, is: what the profile's form makes of it,
        which is the text itself where it is a whole ``str`` in the form already.

        ``pos`` and ``endpos`` read a part of a larger text as ``re.Pattern.match`` does, and the
        length against the input ceiling is the part's. The index of a refusal is into the whole
        text that was passed, in code points, and never into the value.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default an
                ``IdentifierSyntaxError``, an ``IdentifierConstraintError`` or an
                ``IdentifierLimitError``.
            TypeError: if the text is no ``str`` or a position no ``int``.
        """
        start, end = span(text, pos, endpos)
        found = read(self._profile, self._min, self._max, text, start, end)
        if not isinstance(found, str):
            raise self._refused(text, start, end, found)
        return found

    def try_read(self, text: str, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read``, with None in place of a refusal. A wrong type still raises."""
        start, end = span(text, pos, endpos)
        found = read(self._profile, self._min, self._max, text, start, end)
        return found if isinstance(found, str) else None

    def read_str(self, text: str, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The text, or the range of it, as it was given, a plain ``str``, where ``read``
        reads it; refused where that read refuses it.
        """
        start, end = span(text, pos, endpos)
        found = read(self._profile, self._min, self._max, text, start, end)
        if not isinstance(found, str):
            raise self._refused(text, start, end, found)
        return str.__getitem__(text, slice(start, end))

    def try_read_str(self, text: str, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type still raises."""
        start, end = span(text, pos, endpos)
        found = read(self._profile, self._min, self._max, text, start, end)
        return str.__getitem__(text, slice(start, end)) if isinstance(found, str) else None

    def read_value[T](
        self, text: str, value: IdentifierValue[T], /, pos: int = 0, endpos: int = _END
    ) -> T:
        """
        What ``value`` makes of the text, or the range of it, where ``read`` reads it:
        ``value(text, pos, endpos, identifier)``, called once and only for a text read, with the
        range held to the text. What it raises is the read's.

        Raises:
            Exception: what the format's ``read_refusal`` answers, as ``read``'s.
            TypeError: if the text is no ``str``, a position no ``int``, or ``value`` answers None.
        """
        start, end = span(text, pos, endpos)
        found = read(self._profile, self._min, self._max, text, start, end)
        if not isinstance(found, str):
            raise self._refused(text, start, end, found)
        return _made(value(text, start, end, found))

    def try_read_value[T](
        self, text: str, value: IdentifierValue[T], /, pos: int = 0, endpos: int = _END
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. A value of None still raises."""
        start, end = span(text, pos, endpos)
        found = read(self._profile, self._min, self._max, text, start, end)
        if not isinstance(found, str):
            return None
        return _made(value(text, start, end, found))

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        start, end = span(text, pos, endpos)
        return isinstance(read(self._profile, self._min, self._max, text, start, end), str)

    # The write.

    def write(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it, and so where
        ``read`` reads it to the identifier of the text it gives back. It takes no range, as the
        Java's and the TypeScript's take none: a caller slices the text first.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse the
                text, for the same reason at the same index: its ``syntax`` and ``limit``, handed
                the text, or its ``length``, handed no text.
            TypeError: if the text is no ``str``.
        """
        start, end = span(text, 0, _END)
        found = read(self._profile, self._min, self._max, text, start, end)
        if isinstance(found, SyntaxFault):
            raise self._write_refusal.syntax(
                text, self, found.rule, found.where, found.value, found.value_index
            )
        if isinstance(found, LengthFault):
            raise self._write_refusal.length(self, found.constraint, found.size, found.bound)
        if isinstance(found, LimitFault):
            raise self._write_refusal.limit(text, self, found.limit, found.bound, found.where)
        return str.__getitem__(text, slice(start, end))

    def is_writable(self, text: str, /, pos: int = 0, endpos: int = _END) -> bool:
        """
        Whether ``write`` would write the text, or the range of it that ``pos`` and ``endpos``
        give, as the Java's and the TypeScript's check takes one: what ``is_valid`` answers, and,
        as it, raising nothing and calling no refusal.
        """
        return self.is_valid(text, pos, endpos)

    # What the reads and the write share.

    def _refused(
        self, text: str, start: int, end: int, fault: SyntaxFault | LengthFault | LimitFault
    ) -> Exception:
        if isinstance(fault, SyntaxFault):
            return self._read_refusal.syntax(
                text, start, end, self, fault.rule, fault.where, fault.value, fault.value_index
            )
        if isinstance(fault, LengthFault):
            return self._read_refusal.length(
                text, start, end, self, fault.constraint, fault.size, fault.bound
            )
        return self._read_refusal.limit(
            text, start, end, self, fault.limit, fault.bound, fault.where
        )

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._profile != _STANDARD_PROFILE:
            given["profile"] = self._profile
        if self._min != 0:
            given["min_length"] = self._min
        if self._max != DEFAULT_MAX_LENGTH:
            given["max_length"] = self._max
        if self._read_refusal is not _READ:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not _WRITE:
            given["write_refusal"] = self._write_refusal
        return given

    def _key(self) -> tuple[object, ...]:
        return (self._profile, self._min, self._max, self._read_refusal, self._write_refusal)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, IdentifierFormat):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((IdentifierFormat, *self._key()))

    def __repr__(self) -> str:
        return "IdentifierFormat(" + ", ".join(f"{k}={v!r}" for k, v in self._given().items()) + ")"

    def __init_subclass__(cls, **kwargs: object) -> None:
        raise TypeError(f"a {cls.__name__} cannot be subclassed")

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an IdentifierFormat does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an IdentifierFormat does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(IdentifierFormat, **self._given()), ()


def _made[T](made: T) -> T:
    if made is None:
        raise TypeError("the value function answered None, which no read answers")
    return made


class _LibraryReadRefusal:
    """The library's refusal of a read, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: IdentifierFormat,
        rule: Rule,
        index: int,
        value: str | None,
        value_index: int | None,
        /,
    ) -> Exception:
        return IdentifierSyntaxError(rule, index)

    def length(
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: IdentifierFormat,
        constraint: Constraint,
        count: int,
        bound: int,
        /,
    ) -> Exception:
        return IdentifierConstraintError(constraint, bound, count)

    def limit(
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: IdentifierFormat,
        limit: Limit,
        bound: int,
        index: int,
        /,
    ) -> Exception:
        return IdentifierLimitError(limit, bound, index)

    def __repr__(self) -> str:
        return "IdentifierFormat.DEFAULT_READ_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (IdentifierFormat, "DEFAULT_READ_REFUSAL")


class _LibraryWriteRefusal:
    """The library's refusal of a write: what the read's raises for the same text."""

    __slots__ = ()

    def syntax(
        self,
        text: str,
        fmt: IdentifierFormat,
        rule: Rule,
        index: int,
        value: str | None,
        value_index: int | None,
        /,
    ) -> Exception:
        return IdentifierSyntaxError(rule, index)

    def length(
        self, fmt: IdentifierFormat, constraint: Constraint, count: int, bound: int, /
    ) -> Exception:
        return IdentifierConstraintError(constraint, bound, count)

    def limit(
        self, text: str, fmt: IdentifierFormat, limit: Limit, bound: int, index: int, /
    ) -> Exception:
        return IdentifierLimitError(limit, bound, index)

    def __repr__(self) -> str:
        return "IdentifierFormat.DEFAULT_WRITE_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (IdentifierFormat, "DEFAULT_WRITE_REFUSAL")


_READ: IdentifierFormat.ReadRefusal = _LibraryReadRefusal()
_WRITE: IdentifierFormat.WriteRefusal = _LibraryWriteRefusal()
IdentifierFormat.DEFAULT_READ_REFUSAL = _READ
IdentifierFormat.DEFAULT_WRITE_REFUSAL = _WRITE
IdentifierFormat.STANDARD = IdentifierFormat()
