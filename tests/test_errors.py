"""A refusal holds nothing of the text, and is made again only by its constructor."""

import copy
import gc
import pickle
import traceback
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierError,
    IdentifierParser,
    IdentifierProfile,
    IdentifierSyntaxError,
)
from tests.test_profile import _Forged

SECRET = "\u00e9secret\u00e9-\u0301"
PARSER = IdentifierParser(IdentifierProfile(normalization="NFD"))


def _refusal(text: str) -> IdentifierError:
    try:
        PARSER.parse(text)
    except IdentifierError as error:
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


def test_a_syntax_error_has_a_rule_an_index_and_where_the_index_is() -> None:
    error = IdentifierSyntaxError("NOT_IDENTIFIER_CHARACTER", 4, True)
    assert (error.rule, error.index, error.in_value) == ("NOT_IDENTIFIER_CHARACTER", 4, True)
    assert type(error.index) is int and type(error.in_value) is bool
    assert error.args == ("NOT_IDENTIFIER_CHARACTER", 4, True)
    assert str(error) == (
        "the character at index 4 is neither a continue nor a medial one, "
        "counted in the value that the form made of the text"
    )
    assert isinstance(error, IdentifierError) and isinstance(error, ValueError)
    assert str(IdentifierSyntaxError("EMPTY", 0)).startswith("the value has no character")


def test_a_constraint_error_has_a_constraint_and_a_limit() -> None:
    error = IdentifierConstraintError("MAX_LENGTH", 256)
    assert (error.constraint, error.limit) == ("MAX_LENGTH", 256)
    assert error.args == ("MAX_LENGTH", 256)
    assert "256" in str(error) and "UTF-8" in str(error)
    assert isinstance(error, IdentifierError)
    assert not isinstance(error, IdentifierSyntaxError)


@pytest.mark.parametrize(
    "error",
    [
        IdentifierSyntaxError("EMPTY", 0),
        IdentifierSyntaxError("MEDIAL_AT_END", 7, True),
        IdentifierConstraintError("MIN_LENGTH", 3),
    ],
)
def test_an_error_pickles_and_copies_by_its_constructor(error: IdentifierError) -> None:
    for remade in (pickle.loads(pickle.dumps(error)), copy.copy(error), copy.deepcopy(error)):
        assert type(remade) is type(error) and remade.args == error.args
        assert vars(remade) == vars(error) and str(remade) == str(error)


@pytest.mark.parametrize(
    ("cls", "arguments"),
    [
        (IdentifierSyntaxError, ("NOPE", 0, False)),
        (IdentifierSyntaxError, ("EMPTY", -1, False)),
        (IdentifierSyntaxError, ("EMPTY", 0, 1)),
        (IdentifierSyntaxError, ("EMPTY", "0", False)),
        (IdentifierSyntaxError, ("NOT_NORMALIZED", 0, False)),
        (IdentifierConstraintError, ("MAX", 3)),
        (IdentifierConstraintError, ("MAX_LENGTH", -3)),
        (IdentifierConstraintError, ("MAX_LENGTH", True)),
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
    forged = _Forged(lambda: None, ())
    assert forged.arguments == ()


def test_an_index_is_an_int_for_every_rule() -> None:
    for text in ("", "1", "a b", "a" * 400, "\ud800"):
        error = PARSER.refusal(text)
        if isinstance(error, IdentifierSyntaxError):
            assert type(error.index) is int and error.index >= 0
