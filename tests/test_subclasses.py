"""
A subclass of ``str`` is read as the ``str`` it holds, and none of its methods is called by a read,
a write or a check: the text is read through ``str``'s own methods. A name given as an option is
made a plain ``str`` by ``str.__str__`` before it is judged, so that no ``__eq__``, ``__hash__`` or
``__str__`` of a subclass is called. A type is asked of ``type``, and not of ``isinstance``, which
an object that is no ``str`` can answer through its ``__class__``. Each subclass here records every
method of its own that is called, its attributes among them.
"""

from collections.abc import Callable, Iterator
from functools import partial
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    ConfusableScope,
    IdentifierConstraintError,
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierProfile,
    IdentifierSyntaxError,
    IncoherentProfileError,
    Unicode,
    Violation,
    is_normalized,
    normalize,
)
from ltr8.unicode_identifier._unicode import _MAKE, _scope, _Version
from tests import LONE

CALLED: list[str] = []

# The methods of ``str`` a reader could reach for: each is made to record its call.
_STR_METHODS = [
    "__getitem__",
    "__len__",
    "__iter__",
    "__contains__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__hash__",
    "__str__",
    "__repr__",
    "__format__",
    "__add__",
    "__mul__",
    "__mod__",
    "encode",
    "isascii",
    "isidentifier",
    "isdigit",
    "find",
    "index",
    "startswith",
    "endswith",
    "count",
    "split",
    "strip",
    "translate",
    "upper",
    "lower",
    "casefold",
]


def _recorded(name: str, right: Callable[..., Any]) -> Callable[..., Any]:
    def method(self: Any, *args: Any, **kwargs: Any) -> Any:
        CALLED.append(name)
        return right(self, *args, **kwargs)

    return method


def _getattribute(self: Any, name: str) -> Any:
    CALLED.append(f"attribute {name}")
    return object.__getattribute__(self, name)


def _loud() -> Any:
    namespace: dict[str, Any] = {"__slots__": ()}
    namespace |= {name: _recorded(name, getattr(str, name)) for name in _STR_METHODS}
    namespace["__getattribute__"] = _getattribute
    return type("LoudStr", (str,), namespace)


LoudStr = _loud()


def _answer(call: Callable[[], Any]) -> tuple[str, Any]:
    """What a call answers, or the type and the arguments of what it raises."""
    try:
        answer = call()
    except Exception as error:
        return ("raised", (type(error), error.args))
    return ("answered", (type(answer), answer))


def _range(text: str, pos: int, endpos: int, identifier: str) -> tuple[int, int, str]:
    # The value function is handed the caller's own object, and asks nothing of it.
    return pos, endpos, identifier


def _reads(fmt: IdentifierFormat, text: Any, pos: int, endpos: int) -> list[Callable[[], Any]]:
    """Every read and check of the format, of the range of the text, and its write of the text."""
    return [
        lambda: fmt.read(text, pos, endpos),
        lambda: fmt.try_read(text, pos, endpos),
        lambda: fmt.read_str(text, pos, endpos),
        lambda: fmt.try_read_str(text, pos, endpos),
        lambda: fmt.read_value(text, _range, pos, endpos),
        lambda: fmt.try_read_value(text, _range, pos, endpos),
        lambda: fmt.is_valid(text, pos, endpos),
        lambda: fmt.is_writable(text, pos, endpos),
    ]


# Formats that refuse for each reason the library has, and texts that reach each: a text read, one
# the form changes, a syntax refusal before and after a form, each length, a lone surrogate, and
# each limit.
_FORMATS = [
    IdentifierFormat.STANDARD,
    IdentifierFormat(
        profile=IdentifierProfile(medial="-", normalization="NFKC_CASEFOLD"),
        min_length=2,
        max_length=8,
    ),
    IdentifierFormat(profile=IdentifierProfile(normalization="NFD", start_add="$")),
]
_TEXTS = [
    "abc",
    "Stra\u00dfe",
    "e\u0301",
    "x\u00c5-",
    "a--b",
    "1abc",
    "",
    "a",
    "a" * 9,
    "\U00020000" * 3,
    "a" + LONE,
    "q" + "\u0301" * 31,
    "a" * 8193,
    "\ufb2d" + "\u0fb9" * 15,
]


def test_a_str_subclass_is_read_and_written_as_the_str_it_holds() -> None:
    for fmt in _FORMATS:
        for text in _TEXTS:
            for before, after in (("", ""), ("\U0001f600-", "-$")):
                whole = before + text + after
                pos, endpos = len(before), len(before) + len(text)
                loud = LoudStr(whole)
                CALLED.clear()
                for plain_read, loud_read in zip(
                    _reads(fmt, whole, pos, endpos), _reads(fmt, loud, pos, endpos), strict=True
                ):
                    assert _answer(loud_read) == _answer(plain_read), (fmt, ascii(text))
                assert CALLED == [], (fmt, ascii(text), CALLED)
            # A write of the text as given, and its check of the whole.
            loud = LoudStr(text)
            CALLED.clear()
            written = _answer(partial(fmt.write, loud))
            writable = fmt.is_writable(loud)
            assert CALLED == [], (fmt, ascii(text), CALLED)
            assert written == _answer(partial(fmt.write, text)), (fmt, ascii(text))
            assert writable is (written[0] == "answered")
            if written[0] == "answered":
                assert written[1][0] is str


def test_a_str_subclass_is_judged_by_a_profile_and_a_form_as_the_str_it_holds() -> None:
    profile = IdentifierProfile(medial="-")
    for text in ("a-b", "a--b", "1a", "e\u0301", "ab-c-"):
        loud = LoudStr(text)
        CALLED.clear()
        assert profile.violation(loud) == profile.violation(text)
        assert profile.identifier_end(loud, 0) == profile.identifier_end(text, 0)
        for form in ("NFC", "NFKC_CASEFOLD", "ASCII_CASEFOLD", "NONE"):
            made = normalize(form, loud)
            assert type(made) is str and made == normalize(form, text)
            assert is_normalized(form, loud) is is_normalized(form, text)
        assert CALLED == [], (ascii(text), CALLED)


class _Lying(str):
    """
    A name whose ``__eq__`` says it is every name, whose ``__hash__`` is every hash, whose
    ``__str__`` and ``__iter__`` give another, and which records each call.
    """

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        CALLED.append("__eq__")
        return True

    def __ne__(self, other: object) -> bool:
        CALLED.append("__ne__")
        return False

    def __hash__(self) -> int:
        CALLED.append("__hash__")
        return 0

    def __str__(self) -> str:
        CALLED.append("__str__")
        return "NFKC_CASEFOLD"

    def __iter__(self) -> Any:
        CALLED.append("__iter__")
        return iter("_")

    def __len__(self) -> int:
        CALLED.append("__len__")
        return 1


def _profile(**options: Any) -> IdentifierProfile:
    return IdentifierProfile(**options)


def _named(name: str) -> Any:
    """A name as a subclass that lies, typed as no literal, as a caller's own value may be."""
    return _Lying(name)


# Each named option of a profile, with a value that names one thing, one that names another, and
# names that name nothing. A set of characters is a name too: a ``str`` of them.
_OPTIONS: dict[str, tuple[str, str, list[str]]] = {
    "normalization": ("NFD", "NFC", ["nfd", "", "NFD ", "OTHER"]),
    "start_base": ("ASCII", "XID", ["ascii", "", "XID_START"]),
    "continue_base": ("ID", "XID", ["id", "", "XID "]),
    "start_add": ("$", "", []),
    "continue_add": ("\u00b7$", "", []),
    "medial": ("-", "", []),
    "exclude": ("q", "", []),
}


def test_a_named_option_of_a_profile_is_judged_as_the_plain_str_it_holds() -> None:
    for option, (name, other, wrong) in _OPTIONS.items():
        CALLED.clear()
        profile = _profile(**{option: _named(name)})
        plain = _profile(**{option: name})
        # It is held as the plain ``str``, so the profile is equal to one made of it, with one hash.
        held: object = getattr(profile, option)
        assert type(held) is str and held == getattr(plain, option), option
        assert profile == plain and hash(profile) == hash(plain), option
        assert repr(profile) == repr(plain), option
        if name != other:
            assert profile != _profile(**{option: other}), option
        # A format of it reads as a format of the plain name does.
        fmt, same = IdentifierFormat(profile=profile), IdentifierFormat(profile=plain)
        assert fmt == same and hash(fmt) == hash(same), option
        for text in ("abc", "$a", "a-b", "a\u00b7", "q", "A\u0301"):
            assert _answer(partial(fmt.read, text)) == _answer(partial(same.read, text)), option
        for bad in wrong:
            with pytest.raises(ValueError, match=option):
                _profile(**{option: _named(bad)})
        assert CALLED == [], (option, CALLED)


def test_a_form_and_a_name_of_a_refusal_are_judged_as_the_plain_str_they_hold() -> None:
    CALLED.clear()
    assert normalize(_named("NFD"), "\u00e9") == "e\u0301"
    assert is_normalized(_named("NFD"), "\u00e9") is False
    for bad in ("nfd", "", "NFKC_CASEFOLD "):
        with pytest.raises(ValueError, match="form"):
            normalize(_named(bad), "a")
    syntax = IdentifierSyntaxError(_named("EMPTY"), 0)
    constraint = IdentifierConstraintError(_named("MAX_LENGTH"), 3, 4)
    limit = IdentifierLimitError(_named("MARKS_IN_A_ROW"), 30, 1)
    names: list[object] = [syntax.rule, constraint.constraint, limit.limit]
    assert [type(name) for name in names] == [str, str, str]
    assert syntax.args == IdentifierSyntaxError("EMPTY", 0).args
    assert constraint.args == ("MAX_LENGTH", 3, 4)
    assert limit.args == ("MARKS_IN_A_ROW", 30, 1)
    for make in (
        lambda: IdentifierSyntaxError(_named("OTHER"), 0),
        lambda: IdentifierConstraintError(_named("max_length"), 3, 4),
        lambda: IdentifierLimitError(_named("INPUT_LENGTH "), 30, 1),
    ):
        with pytest.raises(ValueError, match=r"^the (rule|constraint|limit) is n"):
            make()
    assert CALLED == [], CALLED


class _NoStr:
    """An object that is no ``str``, whose ``__class__`` says it is one: ``isinstance`` agrees."""

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        return str


def test_an_object_that_says_it_is_a_str_is_refused_by_its_type() -> None:
    lie: Any = _NoStr()
    assert isinstance(_NoStr(), str)
    fmt = IdentifierFormat.STANDARD
    calls: list[Callable[[], object]] = [
        *_reads(fmt, lie, 0, 3),
        lambda: fmt.write(lie),
        lambda: fmt.is_writable(lie),
    ]
    for call in calls:
        with pytest.raises(TypeError, match=r"^the text must be a str, not _NoStr$"):
            call()
    for option in _OPTIONS:
        with pytest.raises(TypeError, match=rf"^{option} must be a str, not _NoStr$"):
            _profile(**{option: lie})
    with pytest.raises(TypeError, match=r"^the form must be a str, not _NoStr$"):
        normalize(lie, "a")
    with pytest.raises(TypeError, match=r"^the text must be a str, not _NoStr$"):
        normalize("NFC", lie)


def _posing_as(cls: type) -> Any:
    """An object of no attribute of ``cls`` whose ``__class__`` says it is one."""

    class Posing:
        @property  # type: ignore[misc]
        def __class__(self) -> type:
            return cls

    made = Posing()
    assert isinstance(made, cls)
    return made


class _Iterating(tuple[str, ...]):
    """A tuple whose ``__iter__`` answers names it does not hold."""

    def __iter__(self) -> Iterator[str]:
        return iter(("other", "names"))


def _one_of_each() -> list[object]:
    scope = Unicode.latest().confusable_scope()
    assert scope.add("paypal") is None
    collision = scope.add("paypa\u04cf")
    assert collision is not None
    violation = IdentifierProfile().violation("1a")
    assert violation is not None
    return [violation, IdentifierProfile(), collision, Unicode.latest(), IdentifierFormat.STANDARD]


@pytest.mark.parametrize("value", _one_of_each(), ids=lambda value: type(value).__name__)
def test_an_object_posing_as_a_value_of_the_library_is_unequal_to_it(value: object) -> None:
    posing = _posing_as(type(value))
    # Where the other is told by ``isinstance``, each of these raises AttributeError.
    assert value != posing and posing != value
    assert not value == posing and not posing == value  # noqa: SIM201
    assert hash(value) == hash(value) and isinstance(hash(posing), int)
    assert value == value  # noqa: PLR0124


def test_an_object_posing_as_an_argument_is_refused_by_its_type() -> None:
    # Where each is told by ``isinstance``: the host's TypeError of ``int.__index__``, a refusal
    # that holds the object, a refusal of a str, and the host's TypeError of an iteration.
    with pytest.raises(TypeError, match=r"^max_length must be an int, not Posing$"):
        IdentifierFormat(max_length=_posing_as(int))
    with pytest.raises(TypeError, match=r"^pos must be an int, not Posing$"):
        IdentifierFormat.STANDARD.read("a", _posing_as(int))
    with pytest.raises(TypeError, match=r"^the violations must be a tuple of Violation$"):
        IncoherentProfileError((_posing_as(Violation),))
    with pytest.raises(TypeError, match=r"^the violations must be a tuple of Violation$"):
        IncoherentProfileError(_posing_as(tuple))
    with pytest.raises(TypeError, match=r"object is not iterable$"):
        Unicode.latest().first_collision(_posing_as(str))
    with pytest.raises(TypeError, match=r"^the names must be a tuple of str$"):
        _scope("17.0", _posing_as(tuple))
    # A tuple of a subclass is read as the tuple it holds, and not as its ``__iter__`` says.
    scope = _scope("17.0", _Iterating(("paypal",)))
    assert len(scope) == 1 and scope.look_alike("paypa\u04cf") == "paypal"
    with pytest.raises(TypeError, match=r"^a ConfusableScope is made by"):
        ConfusableScope(_MAKE, _posing_as(Unicode))
    with pytest.raises(TypeError, match=r"^a Unicode is made by"):
        Unicode(_posing_as(_Version))
