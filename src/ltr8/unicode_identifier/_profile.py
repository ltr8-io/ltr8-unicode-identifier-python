"""
An identifier profile (UAX #31), its violations, and the judgement of a text by one.

``judge`` is the one place a text is read for the shape ``Start Continue* (Medial Continue+)*``.
``violation`` and a format both ask it, and neither makes a ``Violation`` it does not give.
"""

import unicodedata
from collections.abc import Callable
from typing import Any, Final, Self, final

from . import _properties as props
from ._errors import message_of
from ._forms import is_form
from ._joiners import permitted
from ._text import character as one_character
from ._text import plain, position
from ._types import BASES, NORMALIZATIONS, RULES, Base, Normalization, Rule

_INCOHERENT: Final = "the profile is incoherent"

_ASCII_START: Final = frozenset(chr(code) for code in range(0x80) if props.xid_start(chr(code)))
_ASCII_CONTINUE: Final = frozenset(
    chr(code) for code in range(0x80) if props.xid_continue(chr(code))
)

_WITH_INDEX: Final = frozenset(
    {
        "NOT_START_CHARACTER",
        "JOINER_OUT_OF_CONTEXT",
        "MEDIAL_AFTER_MEDIAL",
        "NOT_IDENTIFIER_CHARACTER",
        "MEDIAL_AT_END",
        "RESTRICTED_CHARACTER",
    }
)
_WITHOUT_CODE_POINT: Final = frozenset({"EMPTY", "NOT_NORMALIZED", "EMPTY_START_SET"})


def _no_subclass(cls: type) -> None:
    # ``@final`` binds a type checker alone: a subclass could change what a judgement reads.
    raise TypeError(f"a {cls.__name__} cannot be subclassed")


def _no_construction(cls: type) -> None:
    raise TypeError(f"a {cls.__name__} is made by the library alone")


class _Make:
    """The private key to a class that the library alone makes."""

    __slots__ = ()


_MAKE: Final = _Make()


@final
class Violation:
    """
    What is wrong with a text as an identifier of a profile, or with the profile.

    The library makes it: a caller reads it. ``message`` is for reading and holds an index and
    words of the library's, and no character of any text.

    Attributes:
        rule: One of ``'EMPTY'``, ``'NOT_NORMALIZED'``, ``'NOT_START_CHARACTER'``,
            ``'JOINER_OUT_OF_CONTEXT'``, ``'MEDIAL_AFTER_MEDIAL'``, ``'NOT_IDENTIFIER_CHARACTER'``,
            ``'MEDIAL_AT_END'`` and ``'RESTRICTED_CHARACTER'``, of a text, and
            ``'EMPTY_START_SET'``, ``'MEDIAL_ALSO_START_OR_CONTINUE'`` and
            ``'INVISIBLE_ADDITION'``, of a profile that is incoherent.
        index: The place of the character in the text, in code points, or None where the rule has
            none: an empty text, a text that is not in the form, and a fault of a profile.
        code_point: The character, a ``str`` of one character, or None where there is none: an
            empty text, a text not in the form, and a profile with no Start character.
        message: The rule in words.
    """

    __slots__ = ("code_point", "index", "message", "rule")

    rule: Rule
    index: int | None
    code_point: str | None
    message: str

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        if not (len(args) == 1 and not kwargs and args[0] is _MAKE):
            _no_construction(cls)
        return super().__new__(cls)

    @classmethod
    def _of(cls, rule: Rule, index: int | None, code_point: str | None) -> Self:
        made = cls(_MAKE)
        object.__setattr__(made, "rule", rule)
        object.__setattr__(made, "index", index)
        object.__setattr__(made, "code_point", code_point)
        object.__setattr__(made, "message", message_of(rule, index))
        return made

    def _fields(self) -> tuple[Rule, int | None, str | None]:
        return self.rule, self.index, self.code_point

    def __eq__(self, other: object) -> bool:
        if type(other) is not Violation:
            return NotImplemented
        return self._fields() == other._fields()

    def __hash__(self) -> int:
        return hash((Violation, *self._fields()))

    def __repr__(self) -> str:
        rule, index, code_point = self._fields()
        # The character is left out: a log of a refusal is otherwise a log of the text.
        shown = None if code_point is None else ".."
        return f"Violation(rule={rule!r}, index={index!r}, code_point={shown!r})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Violation does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a Violation does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _violation, self._fields()


def _violation(rule: object, index: object, code_point: object) -> Violation:
    """A violation made from its fields, which are judged as the library's own make them."""
    if not issubclass(type(rule), str):
        raise TypeError(f"the rule must be a str, not {type(rule).__name__}")
    name = plain(rule)
    known = [r for r in RULES if r == name]
    if not known:
        raise ValueError("the rule is none that a violation has")
    kind = known[0]
    at: int | None = None
    if index is None:
        if kind in _WITH_INDEX:
            raise ValueError("the rule has an index")
    else:
        if kind not in _WITH_INDEX:
            raise ValueError("the rule has no index")
        at = position(index, "index")
        if at < 0:
            raise ValueError("the index is below 0")
    mark: str | None = None
    if code_point is None:
        if kind not in _WITHOUT_CODE_POINT:
            raise ValueError("the rule has a code point")
    else:
        if kind in _WITHOUT_CODE_POINT:
            raise ValueError("the rule has no code point")
        mark = one_character(code_point)
    return Violation._of(kind, at, mark)


class IncoherentProfileError(ValueError):
    """
    Raised when a profile admits nothing or is ambiguous, or has a character that cannot be seen
    added to it.

    Attributes:
        violations: Everything that is wrong, as ``Violation`` of no index, in this order:
            ``EMPTY_START_SET`` where no character is Start; ``MEDIAL_ALSO_START_OR_CONTINUE`` for
            each medial character that is Start or Continue; ``INVISIBLE_ADDITION`` for each
            character of the Start additions, then of the Continue additions, then of the medial
            characters, that is default ignorable, a control, or a white space other than U+0020,
            excluded or not. The characters of each set are gone through in the order of their code
            points.
    """

    violations: tuple[Violation, ...]

    def __init__(self, violations: tuple[Violation, ...]) -> None:
        if not issubclass(type(violations), tuple) or not all(
            type(found) is Violation for found in tuple.__iter__(violations)
        ):
            raise TypeError("the violations must be a tuple of Violation")
        if not violations:
            raise ValueError("an incoherent profile has at least one violation")
        super().__init__(violations)
        self.violations = violations

    def __reduce__(self) -> tuple[Any, ...]:
        return type(self), self.args

    def __setstate__(self, state: object) -> None:
        raise TypeError("an IncoherentProfileError has no state to set")

    def __str__(self) -> str:
        count = len(self.violations)
        return f"{_INCOHERENT}: {count} fault{'' if count == 1 else 's'}, in its violations"


def _base(name: object, option: str) -> Base:
    if not issubclass(type(name), str):
        raise TypeError(f"{option} must be a str, not {type(name).__name__}")
    given = plain(name)
    for base in BASES:
        if base == given:
            return base
    raise ValueError(f"{option} is none of " + ", ".join(BASES))


def _form(name: object) -> Normalization:
    if not issubclass(type(name), str):
        raise TypeError(f"normalization must be a str, not {type(name).__name__}")
    given = plain(name)
    for form in NORMALIZATIONS:
        if form == given:
            return form
    raise ValueError("normalization is none of " + ", ".join(NORMALIZATIONS))


def _characters(text: object, option: str) -> str:
    """The characters of a text in the order of their code points, each once."""
    if not issubclass(type(text), str):
        raise TypeError(f"{option} must be a str, not {type(text).__name__}")
    return "".join(sorted(set(plain(text))))


def _base_start(base: Base) -> Callable[[str], bool]:
    if base == "XID":
        return props.xid_start
    if base == "ID":
        return props.id_start
    if base == "ASCII":
        return _ASCII_START.__contains__
    return _never


def _base_continue(base: Base) -> Callable[[str], bool]:
    if base == "XID":
        return props.xid_continue
    if base == "ID":
        return props.id_continue
    if base == "ASCII":
        return _ASCII_CONTINUE.__contains__
    return _never


def _never(character: str) -> bool:
    return False


@final
class IdentifierProfile:
    """
    An identifier profile of UAX #31: the characters of an identifier and the form it is in.

    ``identifier := Start Continue* (Medial Continue+)*``, where Start is the Start base and its
    additions less the exclusions, Continue the Continue base and its additions less the
    exclusions, and Medial the medial characters. The exclusions are taken out of Start and
    Continue, and not out of the medial characters. A character added and excluded too is judged as
    added, by ``adds``, and by the rule ``INVISIBLE_ADDITION``.

    It is immutable, so it may be shared between threads. Two profiles of the same sets and form
    are equal, whatever order and repetitions the texts were given in, and an option at its
    default is the option left out. Every option is by keyword.

    Args:
        start_base: ``'XID'``, ``'ID'``, ``'ASCII'`` or ``'NONE'``. ``'XID'`` is ``XID_Start``,
            ``'ID'`` is ``ID_Start``, ``'ASCII'`` the members of ``'XID'`` below U+0080, and
            ``'NONE'`` nothing.
        continue_base: As ``start_base``, for ``XID_Continue``, ``ID_Continue``, and the letters,
            the digits and ``_`` below U+0080.
        start_add: The characters added to Start, as a ``str`` whose order and repetitions mean
            nothing.
        continue_add: The characters added to Continue.
        medial: The medial characters.
        exclude: The characters taken out of Start and Continue.
        normalization: The form that a text is in, ``'NFC'`` by default: ``'NONE'``, ``'NFC'``,
            ``'NFD'``, ``'NFKC'``, ``'NFKD'``, ``'NFKC_CASEFOLD'`` or ``'ASCII_CASEFOLD'``.

    Raises:
        TypeError: if an option is no ``str``.
        ValueError: if a name is none of those above.
        IncoherentProfileError: if the profile admits nothing or is ambiguous.
    """

    __slots__ = (
        "_continue",
        "_continue_add",
        "_continue_base",
        "_continue_set",
        "_exclude",
        "_exclude_set",
        "_form",
        "_medial",
        "_medial_set",
        "_start",
        "_start_add",
        "_start_base",
        "_start_set",
    )

    _start_base: Base
    _continue_base: Base
    _start_add: str
    _continue_add: str
    _medial: str
    _exclude: str
    _form: Normalization
    _start_set: frozenset[str]
    _continue_set: frozenset[str]
    _medial_set: frozenset[str]
    _exclude_set: frozenset[str]
    _start: Callable[[str], bool]
    _continue: Callable[[str], bool]

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __init__(
        self,
        *,
        start_base: Base = "XID",
        continue_base: Base = "XID",
        start_add: str = "",
        continue_add: str = "",
        medial: str = "",
        exclude: str = "",
        normalization: Normalization = "NFC",
    ) -> None:
        held = object.__setattr__
        held(self, "_start_base", _base(start_base, "start_base"))
        held(self, "_continue_base", _base(continue_base, "continue_base"))
        held(self, "_start_add", _characters(start_add, "start_add"))
        held(self, "_continue_add", _characters(continue_add, "continue_add"))
        held(self, "_medial", _characters(medial, "medial"))
        held(self, "_exclude", _characters(exclude, "exclude"))
        held(self, "_form", _form(normalization))
        held(self, "_start_set", frozenset(self._start_add))
        held(self, "_continue_set", frozenset(self._continue_add))
        held(self, "_medial_set", frozenset(self._medial))
        held(self, "_exclude_set", frozenset(self._exclude))
        held(self, "_start", _base_start(self._start_base))
        held(self, "_continue", _base_continue(self._continue_base))
        faults = self._incoherence()
        if faults:
            raise IncoherentProfileError(faults)

    @property
    def start_base(self) -> Base:
        """The base of Start."""
        return self._start_base

    @property
    def continue_base(self) -> Base:
        """The base of Continue."""
        return self._continue_base

    @property
    def start_add(self) -> str:
        """The characters added to Start, in the order of their code points, each once."""
        return self._start_add

    @property
    def continue_add(self) -> str:
        """The characters added to Continue, in the order of their code points, each once."""
        return self._continue_add

    @property
    def medial(self) -> str:
        """The medial characters, in the order of their code points, each once."""
        return self._medial

    @property
    def exclude(self) -> str:
        """The characters taken out of Start and Continue, in the order of their code points."""
        return self._exclude

    @property
    def normalization(self) -> Normalization:
        """The form that a text is in."""
        return self._form

    def _is_start(self, character: str) -> bool:
        return (
            self._start(character) or character in self._start_set
        ) and character not in self._exclude_set

    def _is_continue(self, character: str) -> bool:
        return (
            self._continue(character) or character in self._continue_set
        ) and character not in self._exclude_set

    def _incoherence(self) -> tuple[Violation, ...]:
        found: list[Violation] = []
        if not self._has_start():
            found.append(Violation._of("EMPTY_START_SET", None, None))
        for mark in self._medial:
            if self._is_start(mark) or self._is_continue(mark):
                found.append(Violation._of("MEDIAL_ALSO_START_OR_CONTINUE", None, mark))
        for text in (self._start_add, self._continue_add, self._medial):
            for mark in text:
                if _cannot_be_seen(mark):
                    found.append(Violation._of("INVISIBLE_ADDITION", None, mark))
        return tuple(found)

    def _has_start(self) -> bool:
        if any(mark not in self._exclude_set for mark in self._start_add):
            return True
        if self._start_base in ("XID", "ID"):
            # No finite list of exclusions takes out every character of a base of that size.
            return True
        if self._start_base == "ASCII":
            return any(mark not in self._exclude_set for mark in _ASCII_START)
        return False

    def is_start(self, character: str, /) -> bool:
        """Whether the character starts an identifier of the profile."""
        return self._is_start(one_character(character))

    def is_continue(self, character: str, /) -> bool:
        """Whether the character continues an identifier of the profile."""
        return self._is_continue(one_character(character))

    def is_medial(self, character: str, /) -> bool:
        """Whether the character is one of the medial characters."""
        return one_character(character) in self._medial_set

    def is_identifier_character(self, character: str, /) -> bool:
        """Whether the character starts, continues or joins an identifier of the profile."""
        mark = one_character(character)
        return self._is_start(mark) or self._is_continue(mark) or mark in self._medial_set

    def adds(self, character: str, /) -> bool:
        """
        Whether the profile itself adds the character: it is in the Start additions, the Continue
        additions or the medial characters, excluded or not.
        """
        mark = one_character(character)
        return mark in self._start_set or mark in self._continue_set or mark in self._medial_set

    def violation(self, text: str, /) -> Violation | None:
        """
        What is wrong with the text as an identifier of the profile, or None. The text is judged
        whole first, and then from the left, and the first fault is the answer: ``EMPTY``,
        ``NOT_NORMALIZED`` where it is not in the profile's form, ``NOT_START_CHARACTER`` for the
        first character, then from the second ``JOINER_OUT_OF_CONTEXT``, ``MEDIAL_AFTER_MEDIAL`` and
        ``NOT_IDENTIFIER_CHARACTER`` at the character, and ``MEDIAL_AT_END`` at the last. The
        context of a joiner is asked of the text as it is, whatever the form.

        The judgement reads each character, and the host's form of a long run of marks is quadratic
        in it on CPython 3.12.0, 3.13.0 and 3.14.0, so a caller of untrusted text limits its length
        first.

        Raises:
            TypeError: if the text is no ``str``.
        """
        value = plain(text)
        found = judge(self, value, True)
        if found is None:
            return None
        rule, index = found
        if index is None:
            return Violation._of(rule, None, None)
        return Violation._of(rule, index, value[index])

    def identifier_end(self, text: str, index: int, /) -> int:
        """
        Where the identifier that starts at ``index`` ends: the end of the longest run from there
        that has the shape of an identifier, or ``index`` itself where no Start character stands
        there. A medial character is part of the run only where a Continue character follows it.
        Neither the form nor the context of a joiner is asked. ``len(text)`` is an index.

        Raises:
            TypeError: if the text is no ``str`` or the index no ``int``.
            IndexError: if the index is below 0 or past the end of the text.
        """
        value = plain(text)
        start = position(index, "index")
        size = len(value)
        if not 0 <= start <= size:
            raise IndexError("the index is not in the text")
        if start == size or not self._is_start(value[start]):
            return start
        end = start + 1
        while end < size:
            mark = value[end]
            if self._is_continue(mark):
                end += 1
            elif mark in self._medial_set and end + 1 < size and self._is_continue(value[end + 1]):
                end += 2
            else:
                break
        return end

    def _given(self) -> dict[str, str]:
        given = {
            "start_base": self._start_base,
            "continue_base": self._continue_base,
            "start_add": self._start_add,
            "continue_add": self._continue_add,
            "medial": self._medial,
            "exclude": self._exclude,
            "normalization": self._form,
        }
        return {name: value for name, value in given.items() if value != _DEFAULTS[name]}

    def _key(self) -> tuple[str, ...]:
        return (
            self._start_base,
            self._continue_base,
            self._start_add,
            self._continue_add,
            self._medial,
            self._exclude,
            self._form,
        )

    def __eq__(self, other: object) -> bool:
        if type(other) is not IdentifierProfile:
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((IdentifierProfile, *self._key()))

    def __repr__(self) -> str:
        return (
            "IdentifierProfile(" + ", ".join(f"{k}={v!r}" for k, v in self._given().items()) + ")"
        )

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an IdentifierProfile does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an IdentifierProfile does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _profile, tuple(self._key())


_DEFAULTS: Final = {
    "start_base": "XID",
    "continue_base": "XID",
    "start_add": "",
    "continue_add": "",
    "medial": "",
    "exclude": "",
    "normalization": "NFC",
}


def _profile(
    start_base: Base,
    continue_base: Base,
    start_add: str,
    continue_add: str,
    medial: str,
    exclude: str,
    normalization: Normalization,
) -> IdentifierProfile:
    """A profile made again from its fields, by the constructor that judges them."""
    return IdentifierProfile(
        start_base=start_base,
        continue_base=continue_base,
        start_add=start_add,
        continue_add=continue_add,
        medial=medial,
        exclude=exclude,
        normalization=normalization,
    )


def _cannot_be_seen(character: str) -> bool:
    return (
        props.default_ignorable(character)
        or unicodedata.category(character) == "Cc"
        or (props.whitespace(character) and character != " ")
    )


def judge(
    profile: IdentifierProfile, text: str, check_form: bool
) -> tuple[Rule, int | None] | None:
    """
    The first fault of ``text`` as an identifier of the profile, as a rule and an index of the
    text, or None where it has none. ``check_form`` asks whether the text is in the profile's form,
    which a format's value always is.
    """
    size = len(text)
    if size == 0:
        return "EMPTY", None
    if check_form and not is_form(profile._form, text):
        return "NOT_NORMALIZED", None
    if not profile._is_start(text[0]):
        return "NOT_START_CHARACTER", 0
    medial = profile._medial_set
    after_medial = False
    for index in range(1, size):
        mark = text[index]
        if profile._is_continue(mark):
            if mark in (props.ZWNJ, props.ZWJ) and not permitted(text, index):
                return "JOINER_OUT_OF_CONTEXT", index
            after_medial = False
        elif mark in medial:
            if after_medial:
                return "MEDIAL_AFTER_MEDIAL", index
            after_medial = True
        else:
            return "NOT_IDENTIFIER_CHARACTER", index
    if after_medial:
        return "MEDIAL_AT_END", size - 1
    return None
