"""A parser: its entry points, its range, its lengths, its refusals and its identity."""

import copy
import pickle
import sys
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierParser,
    IdentifierParserError,
    IdentifierProfile,
    IdentifierSyntaxError,
    normalize,
)
from tests import LONE, LONE_LOW
from tests.test_conformance_suite import HOST_IS_15_0
from tests.test_profile import _Forged

DEFAULT = IdentifierParser(IdentifierProfile())


def test_it_reads_a_value_in_the_form_of_the_profile() -> None:
    assert DEFAULT.parse("abc") == "abc"
    assert IdentifierParser(IdentifierProfile(normalization="NFKC_CASEFOLD")).parse("ABC") == "abc"
    assert IdentifierParser(IdentifierProfile(normalization="NFD")).parse("\u00e9") == "e\u0301"


def test_the_four_entry_points_agree() -> None:
    for text in ("abc", "", "1a", "a b", "a" * 300, f"a{LONE}"):
        parsed: Any
        try:
            parsed = DEFAULT.parse(text)
        except IdentifierParserError as error:
            parsed = error
        tried = DEFAULT.try_parse(text)
        refusal = DEFAULT.refusal(text)
        if isinstance(parsed, str):
            assert tried == parsed and refusal is None and DEFAULT.is_valid(text)
        else:
            assert tried is None and not DEFAULT.is_valid(text)
            assert refusal is not None
            assert type(refusal) is type(parsed) and refusal.args == parsed.args


def test_it_reads_a_range_and_an_index_is_into_the_whole_text() -> None:
    text = "--abc--"
    assert DEFAULT.parse(text, 2, 5) == "abc"
    with pytest.raises(IdentifierSyntaxError) as raised:
        DEFAULT.parse(text, 2, 7)
    assert (raised.value.rule, raised.value.index, raised.value.in_value) == (
        "NOT_IDENTIFIER_CHARACTER",
        5,
        False,
    )
    with pytest.raises(IdentifierSyntaxError) as at_start:
        DEFAULT.parse(text, 0, 3)
    assert (at_start.value.rule, at_start.value.index) == ("NOT_START_CHARACTER", 0)
    assert DEFAULT.parse("abc", 1) == "bc" and DEFAULT.parse("abc", 0, 2) == "ab"
    assert DEFAULT.parse("abc", 1, sys.maxsize) == "bc"
    assert DEFAULT.parse("abc", 2, 1 << 70) == "c"
    # A position below 0 is 0, as it is in ``re``, and an end below 0 is an empty text.
    assert DEFAULT.parse("abc", -1) == "abc" and DEFAULT.parse("abc", -9, 2) == "ab"
    empty = DEFAULT.refusal("abc", 0, -1)
    assert isinstance(empty, IdentifierSyntaxError) and (empty.rule, empty.index) == ("EMPTY", 0)
    assert DEFAULT.refusal("ab", 0, 0) is not None and DEFAULT.refusal("ab", 5, 9) is not None


def test_the_halves_of_a_pair_that_a_range_cuts_are_lone_ones() -> None:
    both = "\U0001f600"
    assert DEFAULT.refusal(f"a{both}", 0, 2) is not None
    refusal = DEFAULT.refusal(f"a{both}", 0, 2)
    assert isinstance(refusal, IdentifierSyntaxError) and refusal.index == 1


def test_a_form_that_changes_the_text_gives_an_index_into_its_value() -> None:
    parser = IdentifierParser(IdentifierProfile(normalization="NFD"))
    with pytest.raises(IdentifierSyntaxError) as raised:
        parser.parse("\u00e9-")
    assert (raised.value.rule, raised.value.index, raised.value.in_value) == (
        "NOT_IDENTIFIER_CHARACTER",
        2,
        True,
    )
    assert normalize("NFD", "\u00e9-")[2] == "-"
    unchanged = IdentifierParser(IdentifierProfile(normalization="NFD"))
    with pytest.raises(IdentifierSyntaxError) as same:
        unchanged.parse("a-")
    assert (same.value.index, same.value.in_value) == (1, False)


def test_a_lone_surrogate_is_refused_before_the_form_is_applied() -> None:
    for text, rule, index in (
        (LONE, "NOT_START_CHARACTER", 0),
        (f"a{LONE_LOW}", "NOT_IDENTIFIER_CHARACTER", 1),
        (f"\u00e9{LONE}", "NOT_IDENTIFIER_CHARACTER", 1),
    ):
        refusal = DEFAULT.refusal(text)
        assert isinstance(refusal, IdentifierSyntaxError)
        assert (refusal.rule, refusal.index, refusal.in_value) == (rule, index, False)


def test_a_length_is_in_code_points_whatever_the_octets_of_each() -> None:
    # At the limit, one under and one over, with a character of one to four octets, each of which
    # starts an identifier, and with a lone surrogate, which counts one as a character does.
    limit = 4
    parser = IdentifierParser(IdentifierProfile(), max_length=limit)
    least = IdentifierParser(IdentifierProfile(), min_length=limit, max_length=limit)
    for character in ("a", "\u00e9", "\u4e00", "\U00020000"):
        assert parser.parse(character * (limit - 1)) == character * (limit - 1)
        assert parser.parse(character * limit) == character * limit
        over = parser.refusal(character * (limit + 1))
        assert isinstance(over, IdentifierConstraintError)
        assert (over.constraint, over.bound) == ("MAX_LENGTH", limit)
        under = least.refusal(character * (limit - 1))
        assert isinstance(under, IdentifierConstraintError)
        assert (under.constraint, under.bound) == ("MIN_LENGTH", limit)
        assert least.refusal(character * limit) is None
        assert isinstance(least.refusal(character * (limit + 1)), IdentifierConstraintError)
    # A lone surrogate is one, and is refused for itself and not for its length until the limit is
    # past: `a` and three of them are four.
    fits = parser.refusal("a" + LONE * (limit - 1))
    assert isinstance(fits, IdentifierSyntaxError) and fits.index == 1
    assert isinstance(parser.refusal("a" + LONE * limit), IdentifierConstraintError)
    assert isinstance(least.refusal("a" + LONE * (limit - 2)), IdentifierConstraintError)
    assert isinstance(least.refusal("a" + LONE * (limit - 1)), IdentifierSyntaxError)
    short = IdentifierParser(IdentifierProfile(), min_length=3).refusal("ab")
    assert isinstance(short, IdentifierConstraintError)
    assert (short.constraint, short.bound) == ("MIN_LENGTH", 3)


def test_a_part_of_a_larger_text_is_held_to_its_own_length_in_code_points() -> None:
    parser = IdentifierParser(IdentifierProfile(), max_length=3)
    text = "\U00020000" * 3 + "\u00e9\u00e9\u00e9\u00e9" + "\U00020000" * 3
    assert parser.parse(text, 3, 6) == "\u00e9\u00e9\u00e9"
    assert isinstance(parser.refusal(text, 3, 7), IdentifierConstraintError)
    assert isinstance(parser.refusal(text, 2, 6), IdentifierConstraintError)


def test_a_length_is_judged_before_anything_else_and_a_minimum_first() -> None:
    parser = IdentifierParser(IdentifierProfile(), min_length=5, max_length=5)
    for text, constraint in (("1", "MIN_LENGTH"), ("1" * 9, "MAX_LENGTH"), ("", "MIN_LENGTH")):
        refusal = parser.refusal(text)
        assert isinstance(refusal, IdentifierConstraintError)
        assert refusal.constraint == constraint
    # A length is the text's before the form: e and U+0301 are two code points, and the one that
    # NFC makes of them is one.
    one = IdentifierParser(IdentifierProfile(), max_length=1)
    assert isinstance(one.refusal("e\u0301"), IdentifierConstraintError)
    assert one.refusal("\u00e9") is None


def test_the_default_length_is_256_and_the_upper_bound_is_2048() -> None:
    assert DEFAULT.max_length == 256 and DEFAULT.min_length == 0
    assert DEFAULT.is_valid("a" * 256) and not DEFAULT.is_valid("a" * 257)
    top = IdentifierParser(IdentifierProfile(), max_length=2048)
    assert top.is_valid("a" * 2048) and not top.is_valid("a" * 2049)
    assert IdentifierParser(IdentifierProfile(), max_length=256) == DEFAULT
    assert IdentifierParser(IdentifierProfile(), min_length=0) == DEFAULT
    assert IdentifierParser(IdentifierProfile(), min_length=None, max_length=None) == DEFAULT


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"max_length": 0}, ValueError),
        ({"max_length": -1}, ValueError),
        ({"max_length": 2049}, ValueError),
        ({"min_length": -1}, ValueError),
        ({"min_length": 2049}, ValueError),
        ({"min_length": 3, "max_length": 2}, ValueError),
        ({"min_length": 257}, ValueError),
        ({"max_length": True}, TypeError),
        ({"max_length": 1.0}, TypeError),
        ({"max_length": "1"}, TypeError),
    ],
)
def test_lengths_that_make_no_parser_are_refused(options: dict[str, Any], error: type) -> None:
    with pytest.raises(error):
        IdentifierParser(IdentifierProfile(), **options)


def test_a_parser_is_made_of_a_profile_alone() -> None:
    with pytest.raises(TypeError):
        IdentifierParser("a")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        IdentifierParser(IdentifierProfile(), 5)  # type: ignore[call-arg]


@pytest.mark.parametrize("bad", [None, 1, b"a", ["a"]])
def test_a_text_that_is_no_str_is_a_type_error(bad: Any) -> None:
    for call in (DEFAULT.parse, DEFAULT.try_parse, DEFAULT.is_valid, DEFAULT.refusal):
        with pytest.raises(TypeError):
            call(bad)


@pytest.mark.parametrize("bad", [None, 1.5, "1", True])
def test_a_range_that_is_no_int_is_a_type_error(bad: Any) -> None:
    with pytest.raises(TypeError):
        DEFAULT.parse("abc", bad)
    with pytest.raises(TypeError):
        DEFAULT.parse("abc", 0, bad)


def test_a_parser_is_one_by_its_options_and_pickles_and_copies_by_them() -> None:
    a = IdentifierParser(IdentifierProfile(medial="-"), max_length=10)
    b = IdentifierParser(
        IdentifierProfile(medial="-", start_base="XID"), min_length=0, max_length=10
    )
    assert a == b and hash(a) == hash(b) and repr(a) == repr(b)
    assert a != DEFAULT and a != IdentifierParser(IdentifierProfile(medial="-"))
    assert repr(DEFAULT) == "IdentifierParser(profile=IdentifierProfile())"
    assert "max_length=10" in repr(a) and "min_length" not in repr(a)
    for remade in (pickle.loads(pickle.dumps(a)), copy.copy(a), copy.deepcopy(a)):
        assert remade == a and hash(remade) == hash(a) and repr(remade) == repr(a)
    with pytest.raises(AttributeError):
        a.max_length = 5  # type: ignore[misc]
    with pytest.raises(AttributeError):
        a.other = 5
    with pytest.raises(TypeError, match="cannot be subclassed"):

        class Own(IdentifierParser):  # type: ignore[misc]
            pass


def test_a_pickle_of_a_parser_made_by_hand_is_judged_by_its_constructor() -> None:
    remake, (profile, low, high) = a_reduce(DEFAULT)
    for arguments in ((profile, 0, 0), (profile, 5, 3), (profile, 0, 2049), ("profile", 0, 256)):
        with pytest.raises((ValueError, TypeError)):
            pickle.loads(pickle.dumps(_Forged(remake, arguments)))
    assert low == 0 and high == 256


def a_reduce(parser: IdentifierParser) -> tuple[Any, tuple[Any, ...]]:
    remake, arguments = parser.__reduce__()
    return remake, arguments


def test_a_joiner_in_a_value_is_judged_by_its_context() -> None:
    parser = IdentifierParser(IdentifierProfile())
    arabic = "\u0628\u200c\u064e\u0628"
    refusal = parser.refusal("a\u200cb")
    assert isinstance(refusal, IdentifierSyntaxError)
    if HOST_IS_15_0:
        # Neither joiner is XID_Continue in Unicode 15.0, so none is read in any context.
        assert (refusal.rule, refusal.index) == ("NOT_IDENTIFIER_CHARACTER", 1)
        assert not parser.is_valid(arabic)
    else:
        assert (refusal.rule, refusal.index) == ("JOINER_OUT_OF_CONTEXT", 1)
        assert parser.parse(arabic) == arabic


def test_a_parser_with_a_least_length_keeps_it_through_a_pickle_and_a_copy() -> None:
    parser = IdentifierParser(IdentifierProfile(medial="-"), min_length=3, max_length=100)
    assert (parser.min_length, parser.max_length) == (3, 100)
    assert parser != IdentifierParser(IdentifierProfile(medial="-"), max_length=100)
    assert "min_length=3" in repr(parser) and "max_length=100" in repr(parser)
    for remade in (pickle.loads(pickle.dumps(parser)), copy.copy(parser), copy.deepcopy(parser)):
        assert remade == parser and hash(remade) == hash(parser) and repr(remade) == repr(parser)
        assert (remade.min_length, remade.max_length) == (3, 100)
        assert remade.profile == parser.profile
        refused = remade.refusal("ab")
        assert isinstance(refused, IdentifierConstraintError)
        assert (refused.constraint, refused.bound) == ("MIN_LENGTH", 3)
        assert remade.refusal("a" * 101) is not None and remade.is_valid("abc")
