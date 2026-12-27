"""A refusal holds nothing of the text, and is made again only by its constructor."""

import copy
import gc
import pickle
import traceback
import types
from typing import Any, get_args

import pytest

from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierParserError,
    IdentifierProfile,
    IdentifierSyntaxError,
    Normalization,
)
from tests import refusal_of
from tests.test_profile import _Forged

SECRET = "\u00e9secret\u00e9-\u0301"
NFD_FORMAT = IdentifierFormat(profile=IdentifierProfile(normalization="NFD"))


def _refusal(text: str) -> IdentifierParserError:
    try:
        NFD_FORMAT.read(text)
    except IdentifierParserError as error:
        return error
    raise AssertionError("no refusal")


def _held(error: BaseException) -> list[object]:
    """Everything the error holds that could be a part of the text, by each way a caller reads."""
    seen = [str(error), repr(error), *error.args, *vars(error).values(), error.__context__]
    seen += [error.__cause__, error.__dict__, *traceback.format_exception_only(error)]
    return seen


@pytest.mark.parametrize("text", [SECRET, "secret\u0301" + "-", "\u00e9-", "", "a" * 400])
def test_a_refusal_holds_nothing_of_the_text(text: str) -> None:
    error = _refusal(text)
    for held in _held(error):
        shown = repr(held)
        assert "secret" not in shown
        assert "\u00e9" not in shown
        assert "\u0301" not in shown
    assert error.__context__ is None and error.__cause__ is None
    assert error.__suppress_context__ is False or error.__suppress_context__ is True
    for dumped in (pickle.dumps(error, protocol=p) for p in range(pickle.HIGHEST_PROTOCOL + 1)):
        assert b"secret" not in dumped and "\u00e9".encode() not in dumped


def test_nothing_that_the_text_is_is_kept_by_the_error() -> None:
    text = "\u00e9" * 10 + "-"
    error = _refusal(text)
    referred = gc.get_referents(error)
    assert all(not (isinstance(item, str) and "\u00e9" in item) for item in referred)
    assert all(text is not item for item in referred)


def test_a_syntax_error_has_a_rule_and_an_index() -> None:
    error = IdentifierSyntaxError("NOT_IDENTIFIER_CHARACTER", 4)
    assert (error.rule, error.index) == ("NOT_IDENTIFIER_CHARACTER", 4)
    assert type(error.index) is int and not hasattr(error, "in_value")
    assert error.args == ("NOT_IDENTIFIER_CHARACTER", 4)
    assert str(error) == "the character at index 4 is neither a continue nor a medial one"
    assert isinstance(error, IdentifierParserError) and isinstance(error, ValueError)
    assert str(IdentifierSyntaxError("EMPTY", 0)).startswith("the value has no character")


def test_a_constraint_error_has_a_constraint_a_bound_and_a_count() -> None:
    error = IdentifierConstraintError("MAX_LENGTH", 256, 300)
    assert (error.constraint, error.bound, error.count) == ("MAX_LENGTH", 256, 300)
    assert error.args == ("MAX_LENGTH", 256, 300)
    assert "300" not in str(error)
    bare = IdentifierConstraintError("MIN_LENGTH", 2)
    assert (bare.bound, bare.count, bare.args) == (2, None, ("MIN_LENGTH", 2, None))
    with pytest.raises(ValueError, match="count is below 0"):
        IdentifierConstraintError("MIN_LENGTH", 2, -1)
    with pytest.raises(TypeError, match="count must be an int"):
        IdentifierConstraintError("MIN_LENGTH", 2, True)
    assert "256" in str(error) and "code points" in str(error)
    assert "octets" not in str(error) and "UTF-8" not in str(error)
    assert isinstance(error, IdentifierParserError)
    assert not isinstance(error, IdentifierSyntaxError)


def test_a_limit_error_has_a_limit_a_bound_and_an_index() -> None:
    error = IdentifierLimitError("INPUT_LENGTH", 8192, 8192)
    assert (error.limit, error.bound, error.index) == ("INPUT_LENGTH", 8192, 8192)
    assert type(error.bound) is int and type(error.index) is int
    assert error.args == ("INPUT_LENGTH", 8192, 8192)
    assert str(error) == (
        "the text is of more than 8192 code points, the input ceiling that no option moves, "
        "and the code point at index 8192 is the first past it"
    )
    assert "octets" not in str(error) and "UTF-8" not in str(error)
    assert isinstance(error, IdentifierParserError) and isinstance(error, ValueError)
    assert not isinstance(error, IdentifierSyntaxError | IdentifierConstraintError)
    assert not isinstance(IdentifierSyntaxError("EMPTY", 0), IdentifierLimitError)
    assert not isinstance(IdentifierConstraintError("MIN_LENGTH", 1), IdentifierLimitError)
    assert not hasattr(error, "in_value") and not hasattr(error, "constraint")
    marks = IdentifierLimitError("MARKS_IN_A_ROW", 30, 7)
    assert (marks.limit, marks.bound, marks.index) == ("MARKS_IN_A_ROW", 30, 7)
    assert marks.args == ("MARKS_IN_A_ROW", 30, 7)
    assert str(marks) == (
        "the text has more than 30 marks in a row, a limit that no option moves, "
        "and the run starts at index 7"
    )
    assert isinstance(marks, IdentifierParserError) and not hasattr(marks, "in_value")


@pytest.mark.parametrize(
    "error",
    [
        IdentifierSyntaxError("EMPTY", 0),
        IdentifierSyntaxError("MEDIAL_AT_END", 7),
        IdentifierConstraintError("MIN_LENGTH", 3),
        IdentifierConstraintError("MAX_LENGTH", 3, 4),
        IdentifierLimitError("INPUT_LENGTH", 8192, 8192),
        IdentifierLimitError("INPUT_LENGTH", 8192, 10_000),
        IdentifierLimitError("MARKS_IN_A_ROW", 30, 1),
    ],
)
def test_an_error_pickles_and_copies_by_its_constructor(error: IdentifierParserError) -> None:
    for remade in (pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert type(remade) is type(error) and remade.args == error.args
        assert vars(remade) == vars(error) and str(remade) == str(error)


@pytest.mark.parametrize(
    ("cls", "arguments"),
    [
        (IdentifierSyntaxError, ("NOPE", 0)),
        (IdentifierSyntaxError, ("EMPTY", -1)),
        (IdentifierSyntaxError, ("EMPTY", 0, False)),
        (IdentifierSyntaxError, ("EMPTY", "0")),
        (IdentifierSyntaxError, ("NOT_NORMALIZED", 0)),
        (IdentifierConstraintError, ("MAX", 3)),
        (IdentifierConstraintError, ("MAX_LENGTH", -3)),
        (IdentifierConstraintError, ("MAX_LENGTH", True)),
        (IdentifierLimitError, ("MAX_LENGTH", 8192, 8192)),
        (IdentifierLimitError, ("INPUT", 8192, 8192)),
        (IdentifierLimitError, ("MARKS", 30, 1)),
        (IdentifierLimitError, ("MARKS_IN_A_ROW", -1, 1)),
        (IdentifierLimitError, ("MARKS_IN_A_ROW", 30, -1)),
        (IdentifierLimitError, (b"INPUT_LENGTH", 8192, 8192)),
        (IdentifierLimitError, ("INPUT_LENGTH", -1, 8192)),
        (IdentifierLimitError, ("INPUT_LENGTH", 8192, -1)),
        (IdentifierLimitError, ("INPUT_LENGTH", True, 8192)),
        (IdentifierLimitError, ("INPUT_LENGTH", 8192, "8192")),
    ],
)
def test_an_error_made_by_hand_or_by_a_pickle_is_judged(
    cls: type, arguments: tuple[Any, ...]
) -> None:
    with pytest.raises((ValueError, TypeError)):
        cls(*arguments)
    with pytest.raises((ValueError, TypeError)):
        pickle.loads(pickle.dumps(_Forged(cls, arguments)))


def test_an_error_takes_no_state_after_it_is_made() -> None:
    error = IdentifierSyntaxError("EMPTY", 0)
    with pytest.raises(TypeError):
        error.__setstate__({"index": 5})
    with pytest.raises(TypeError):
        IdentifierLimitError("INPUT_LENGTH", 8192, 8192).__setstate__({"index": 5})
    forged = _Forged(lambda: None, ())
    assert forged.arguments == ()


def test_an_index_is_an_int_for_every_rule() -> None:
    for text in ("", "1", "a b", "a" * 400, "\ud800"):
        error = refusal_of(NFD_FORMAT, text)
        if isinstance(error, IdentifierSyntaxError):
            assert type(error.index) is int and error.index >= 0


_SKIPPED = (
    type,
    types.ModuleType,
    types.FunctionType,
    types.BuiltinFunctionType,
    types.MethodType,
    types.CodeType,
    types.FrameType,
    types.TracebackType,
)
_TEXTS = [
    "zqxjv-zqxjv",
    "ZQXJV\u00e9\ufb01\u0301-ZQXJV",
    "zqxjv\u2603zqxjv",
    "ZQXJV\u00e9" * 20 + "-",
]
_PIECES = ("zqxjv", "\u00e9", "\u0301", "\ufb01", "\u2603", "e\u0301")


def _texts_reached(root: object) -> list[object]:
    """Every str and bytes that the object refers to, whatever it is, but for a traceback."""
    seen: set[int] = set()
    found: list[object] = []
    stack = [root]
    while stack:
        item = stack.pop()
        if id(item) in seen or isinstance(item, _SKIPPED):
            continue
        seen.add(id(item))
        if isinstance(item, str | bytes):
            found.append(item)
        else:
            stack.extend(gc.get_referents(item))
    return found


def _holds_a_piece(item: object) -> bool:
    if isinstance(item, bytes):
        shown = item.decode("latin-1")
        pieces = tuple(piece.encode().decode("latin-1") for piece in _PIECES)
    else:
        shown = str(item).lower()
        pieces = tuple(piece.lower() for piece in _PIECES)
    return any(piece in shown for piece in pieces)


@pytest.mark.parametrize("form", get_args(Normalization))
@pytest.mark.parametrize("text", _TEXTS)
def test_every_refusal_of_every_form_holds_nothing_of_the_text(form: str, text: str) -> None:
    profile = IdentifierProfile(normalization=form)  # type: ignore[arg-type]
    fmt = IdentifierFormat(profile=profile)
    with pytest.raises(IdentifierSyntaxError) as raised:
        fmt.read(text)
    refusal = refusal_of(fmt, text)
    assert isinstance(refusal, IdentifierSyntaxError)
    assert (refusal.rule, refusal.index) == (raised.value.rule, raised.value.index)
    for error in (raised.value, refusal):
        assert error.__cause__ is None and error.__context__ is None
        assert not hasattr(error, "text") and not hasattr(error, "value")
        assert not _holds_a_piece(str(error)) and not _holds_a_piece(repr(error))
        for reached in (*_texts_reached(error), *_texts_reached(vars(error))):
            assert not _holds_a_piece(reached), reached
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            assert not _holds_a_piece(pickle.dumps(error, protocol=protocol))
        assert not _holds_a_piece(pickle.dumps(copy.deepcopy(error)))
    found = profile.violation(text)
    assert found is not None
    assert not _holds_a_piece(found.message) and not _holds_a_piece(repr(found))
    assert not _holds_a_piece(str(found.rule))
    # The one character that a violation holds, by design, is its code point and nothing more.
    for reached in _texts_reached(found):
        assert reached is found.code_point or not _holds_a_piece(reached), reached
    assert found.code_point is None or len(found.code_point) == 1


@pytest.mark.parametrize("text", _TEXTS)
def test_a_refusal_of_a_length_holds_nothing_of_the_text(text: str) -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(), min_length=len(text) + 1)
    refusal = refusal_of(fmt, text)
    assert isinstance(refusal, IdentifierConstraintError)
    assert refusal.constraint == "MIN_LENGTH"
    for reached in _texts_reached(refusal):
        assert not _holds_a_piece(reached), reached
    assert not _holds_a_piece(repr(refusal)) and not _holds_a_piece(str(refusal))


@pytest.mark.parametrize("mark", ["\u0301", "\u0f81", "\U0001d167", "\uff9e"])
def test_a_refusal_of_marks_in_a_row_holds_nothing_of_the_text(mark: str) -> None:
    refusal = refusal_of(NFD_FORMAT, "a" + mark * 31)
    assert isinstance(refusal, IdentifierLimitError)
    assert (refusal.limit, refusal.bound, refusal.index) == ("MARKS_IN_A_ROW", 30, 1)
    assert refusal.__context__ is None and refusal.__cause__ is None
    for reached in _texts_reached(refusal):
        assert mark not in str(reached), reached
    shown = [str(refusal), repr(refusal), *map(repr, refusal.args), repr(vars(refusal))]
    for spelling in _spellings(mark):
        if not spelling.isdigit():
            assert all(spelling not in item for item in shown), (spelling, shown)
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        assert mark.encode("utf-8") not in pickle.dumps(refusal, protocol)


@pytest.mark.parametrize("character", ["\u00e9", "\u5bc6", "\U0001f9e8", "\ud835"])
def test_a_refusal_of_the_input_ceiling_holds_nothing_of_the_text(character: str) -> None:
    refusal = refusal_of(NFD_FORMAT, character * 8193)
    assert isinstance(refusal, IdentifierLimitError)
    assert (refusal.limit, refusal.bound, refusal.index) == ("INPUT_LENGTH", 8192, 8192)
    assert refusal.__context__ is None and refusal.__cause__ is None
    for reached in _texts_reached(refusal):
        assert character not in str(reached), reached
    shown = [str(refusal), repr(refusal), *map(repr, refusal.args), repr(vars(refusal))]
    for spelling in _spellings(character):
        # The numbers a message holds are the figure and an index.
        if not spelling.isdigit():
            assert all(spelling not in item for item in shown), (spelling, shown)
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        assert character.encode("utf-8", "surrogatepass") not in pickle.dumps(
            refusal, protocol=protocol
        )


def _spellings(character: str) -> list[str]:
    """Each way that a message might write a character it does not write itself."""
    code = ord(character)
    return [
        character,
        f"U+{code:04X}",
        f"U+{code:04x}",
        f"\\u{code:04x}",
        f"\\U{code:08x}",
        f"\\x{code:02x}" if code < 0x100 else f"{code:04x}",
        f"{code:04X}",
        ascii(character)[1:-1],
        character.encode("utf-8", "surrogatepass").hex(),
        character.encode("utf-8", "surrogatepass").hex().upper(),
        repr(character.encode("utf-8", "surrogatepass"))[2:-1],
        str(code),
    ]


@pytest.mark.parametrize("form", get_args(Normalization))
def test_a_refusal_holds_no_character_of_the_text_written_or_named(form: str) -> None:
    # Characters beyond ASCII of one, two, three and four octets, a lone surrogate, at the fault and
    # beside it, and a text that is refused for its length: each is refused by a different path.
    characters = ["\u00e9", "\u5bc6", "\U0001f9e8", "\u2603", "\ud835", "\u0301"]
    profile = IdentifierProfile(normalization=form)  # type: ignore[arg-type]
    fmt = IdentifierFormat(profile=profile)
    short = IdentifierFormat(profile=profile, max_length=5)
    long = IdentifierFormat(profile=profile, min_length=60)
    refused = 0
    for character in characters:
        texts = [
            f"1{character}",
            f"a{character}!",
            character,
            f"a{character * 8}",
            f"a-{character}",
        ]
        for text in texts:
            for each in (fmt, short, long):
                error = refusal_of(each, text)
                if error is None:
                    continue
                refused += 1
                shown = [str(error), repr(error), *map(repr, error.args), repr(vars(error))]
                for spelling in _spellings(character):
                    # The one number a message holds is an index or a bound, which is small.
                    if spelling.isdigit():
                        continue
                    assert all(spelling not in item for item in shown), (spelling, shown)
    assert refused >= 60
