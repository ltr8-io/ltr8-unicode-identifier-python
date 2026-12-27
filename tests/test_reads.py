"""A fmt: its entry points, its range, its lengths, its refusals and its identity."""

import copy
import functools
import pickle
import sys
import unicodedata
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierParserError,
    IdentifierProfile,
    IdentifierSyntaxError,
    normalize,
)
from tests import LONE, LONE_LOW, refusal_of
from tests.test_conformance_suite import HOST_IS_15_0
from tests.test_profile import _Forged

DEFAULT = IdentifierFormat(profile=IdentifierProfile())


def test_it_reads_a_value_in_the_form_of_the_profile() -> None:
    assert DEFAULT.read("abc") == "abc"
    assert (
        IdentifierFormat(profile=IdentifierProfile(normalization="NFKC_CASEFOLD")).read("ABC")
        == "abc"
    )
    assert (
        IdentifierFormat(profile=IdentifierProfile(normalization="NFD")).read("\u00e9") == "e\u0301"
    )


def test_the_four_entry_points_agree() -> None:
    for text in ("abc", "", "1a", "a b", "a" * 300, f"a{LONE}"):
        parsed: Any
        try:
            parsed = DEFAULT.read(text)
        except IdentifierParserError as error:
            parsed = error
        tried = DEFAULT.try_read(text)
        refusal = refusal_of(DEFAULT, text)
        if isinstance(parsed, str):
            assert tried == parsed and refusal is None and DEFAULT.is_valid(text)
        else:
            assert tried is None and not DEFAULT.is_valid(text)
            assert refusal is not None
            assert type(refusal) is type(parsed) and refusal.args == parsed.args


def test_it_reads_a_range_and_an_index_is_into_the_whole_text() -> None:
    text = "--abc--"
    assert DEFAULT.read(text, 2, 5) == "abc"
    with pytest.raises(IdentifierSyntaxError) as raised:
        DEFAULT.read(text, 2, 7)
    assert (raised.value.rule, raised.value.index) == ("NOT_IDENTIFIER_CHARACTER", 5)
    with pytest.raises(IdentifierSyntaxError) as at_start:
        DEFAULT.read(text, 0, 3)
    assert (at_start.value.rule, at_start.value.index) == ("NOT_START_CHARACTER", 0)
    assert DEFAULT.read("abc", 1) == "bc" and DEFAULT.read("abc", 0, 2) == "ab"
    assert DEFAULT.read("abc", 1, sys.maxsize) == "bc"
    assert DEFAULT.read("abc", 2, 1 << 70) == "c"
    # A position below 0 is 0, as it is in ``re``, and an end below 0 is an empty text.
    assert DEFAULT.read("abc", -1) == "abc" and DEFAULT.read("abc", -9, 2) == "ab"
    empty = refusal_of(DEFAULT, "abc", 0, -1)
    assert isinstance(empty, IdentifierSyntaxError) and (empty.rule, empty.index) == ("EMPTY", 0)
    assert (
        refusal_of(DEFAULT, "ab", 0, 0) is not None and refusal_of(DEFAULT, "ab", 5, 9) is not None
    )


def test_the_halves_of_a_pair_that_a_range_cuts_are_lone_ones() -> None:
    both = "\U0001f600"
    assert refusal_of(DEFAULT, f"a{both}", 0, 2) is not None
    refusal = refusal_of(DEFAULT, f"a{both}", 0, 2)
    assert isinstance(refusal, IdentifierSyntaxError) and refusal.index == 1


def test_a_form_that_changes_the_text_gives_an_index_into_the_text_and_not_its_value() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(normalization="NFD"))
    with pytest.raises(IdentifierSyntaxError) as raised:
        fmt.read("\u00e9-")
    # The value is two code points before the hyphen, and the text is one.
    assert (raised.value.rule, raised.value.index) == ("NOT_IDENTIFIER_CHARACTER", 1)
    assert normalize("NFD", "\u00e9-")[2] == "-"
    with pytest.raises(IdentifierSyntaxError) as larger:
        fmt.read("{\u00e9-}", 1, 3)
    assert larger.value.index == 2
    unchanged = IdentifierFormat(profile=IdentifierProfile(normalization="NFD"))
    with pytest.raises(IdentifierSyntaxError) as same:
        unchanged.read("a-")
    assert same.value.index == 1


def test_a_lone_surrogate_is_refused_before_the_form_is_applied() -> None:
    for text, rule, index in (
        (LONE, "NOT_START_CHARACTER", 0),
        (f"a{LONE_LOW}", "NOT_IDENTIFIER_CHARACTER", 1),
        (f"\u00e9{LONE}", "NOT_IDENTIFIER_CHARACTER", 1),
    ):
        refusal = refusal_of(DEFAULT, text)
        assert isinstance(refusal, IdentifierSyntaxError)
        assert (refusal.rule, refusal.index) == (rule, index)


def test_a_length_is_in_code_points_whatever_the_octets_of_each() -> None:
    # At the limit, one under and one over, with a character of one to four octets, each of which
    # starts an identifier, and with a lone surrogate, which counts one as a character does.
    limit = 4
    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=limit)
    least = IdentifierFormat(profile=IdentifierProfile(), min_length=limit, max_length=limit)
    for character in ("a", "\u00e9", "\u4e00", "\U00020000"):
        assert fmt.read(character * (limit - 1)) == character * (limit - 1)
        assert fmt.read(character * limit) == character * limit
        over = refusal_of(fmt, character * (limit + 1))
        assert isinstance(over, IdentifierConstraintError)
        assert (over.constraint, over.bound, over.count) == ("MAX_LENGTH", limit, limit + 1)
        under = refusal_of(least, character * (limit - 1))
        assert isinstance(under, IdentifierConstraintError)
        assert (under.constraint, under.bound, under.count) == ("MIN_LENGTH", limit, limit - 1)
        assert refusal_of(least, character * limit) is None
        assert isinstance(refusal_of(least, character * (limit + 1)), IdentifierConstraintError)
    # A lone surrogate is one, and has no value, so it is refused for itself and never for a length:
    # a text of `a` and one, and of `a` and as many as the limit, are refused alike.
    for count in (limit - 2, limit - 1, limit, limit + 5):
        for each in (fmt, least):
            refused = refusal_of(each, "a" + LONE * count)
            assert isinstance(refused, IdentifierSyntaxError)
            assert (refused.rule, refused.index) == ("NOT_IDENTIFIER_CHARACTER", 1)
    short = refusal_of(IdentifierFormat(profile=IdentifierProfile(), min_length=3), "ab")
    assert isinstance(short, IdentifierConstraintError)
    assert (short.constraint, short.bound, short.count) == ("MIN_LENGTH", 3, 2)


def test_a_part_of_a_larger_text_is_held_to_its_own_length_in_code_points() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=3)
    text = "\U00020000" * 3 + "\u00e9\u00e9\u00e9\u00e9" + "\U00020000" * 3
    assert fmt.read(text, 3, 6) == "\u00e9\u00e9\u00e9"
    for pos, endpos in ((3, 7), (2, 6)):
        refused = refusal_of(fmt, text, pos, endpos)
        assert isinstance(refused, IdentifierConstraintError)
        assert (refused.bound, refused.count) == (3, 4)


def test_a_length_is_judged_on_the_value_before_the_profile_and_a_minimum_first() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(), min_length=5, max_length=5)
    for text, constraint in (("1", "MIN_LENGTH"), ("1" * 9, "MAX_LENGTH"), ("", "MIN_LENGTH")):
        refusal = refusal_of(fmt, text)
        assert isinstance(refusal, IdentifierConstraintError)
        assert refusal.constraint == constraint
    # A text under the least is refused for it, and a least is asked before a greatest.
    crossed = IdentifierFormat(profile=IdentifierProfile(), min_length=3, max_length=3)
    short = refusal_of(crossed, "12")
    assert isinstance(short, IdentifierConstraintError) and short.constraint == "MIN_LENGTH"


def test_a_length_counts_the_value_that_the_form_makes_and_not_the_text() -> None:
    # e and U+0301 are two code points of the text, and NFC makes one of them: a greatest of 1
    # admits them, and a least of 2 does not.
    one = IdentifierFormat(profile=IdentifierProfile(), max_length=1)
    assert one.read("e\u0301") == "\u00e9" and refusal_of(one, "\u00e9") is None
    two = IdentifierFormat(profile=IdentifierProfile(), min_length=2)
    refusal = refusal_of(two, "e\u0301")
    assert isinstance(refusal, IdentifierConstraintError)
    assert (refusal.constraint, refusal.bound, refusal.count) == ("MIN_LENGTH", 2, 1)
    assert refusal_of(two, "\u00e9\u00e9") is None
    # The other way: one code point that NFD makes two.
    nfd = IdentifierProfile(normalization="NFD")
    assert IdentifierFormat(profile=nfd, max_length=2).read("\u00e9") == "e\u0301"
    assert IdentifierFormat(profile=nfd, min_length=2).is_valid("\u00e9")
    over = refusal_of(IdentifierFormat(profile=nfd, max_length=1), "\u00e9")
    assert isinstance(over, IdentifierConstraintError) and over.constraint == "MAX_LENGTH"
    assert (over.bound, over.count) == (1, 2)
    # A text of 128 soft hyphens has no value under NFKC_CASEFOLD: a least of 1 refuses it, and
    # with none it is empty.
    folding = IdentifierProfile(normalization="NFKC_CASEFOLD")
    hyphens = "\u00ad" * 128
    short = refusal_of(IdentifierFormat(profile=folding, min_length=1), hyphens)
    assert isinstance(short, IdentifierConstraintError) and short.constraint == "MIN_LENGTH"
    assert (short.bound, short.count) == (1, 0)
    empty = refusal_of(IdentifierFormat(profile=folding), hyphens)
    assert isinstance(empty, IdentifierSyntaxError) and empty.rule == "EMPTY"
    # Soft hyphens past the greatest are no length of a value that holds none of them.
    assert IdentifierFormat(profile=folding, max_length=4).read("ab" + hyphens + "cd") == "abcd"
    # A text over the greatest that its form shortens is read, and one that it lengthens is not.
    assert IdentifierFormat(profile=folding, max_length=1).read("\u00ad" * 300 + "A") == "a"
    stretched = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC"), max_length=17)
    refusal = refusal_of(stretched, "\ufdfa")
    assert isinstance(refusal, IdentifierConstraintError) and refusal.constraint == "MAX_LENGTH"
    assert (refusal.bound, refusal.count) == (17, 18)
    assert len(normalize("NFKC", "\ufdfa")) == 18
    # A write counts as its read does: the value the form makes, the figure held to the bound.
    with pytest.raises(IdentifierConstraintError) as caught:
        stretched.write("\ufdfa")
    assert (caught.value.bound, caught.value.count) == (17, 18)
    with pytest.raises(IdentifierConstraintError) as caught:
        IdentifierFormat(max_length=3).write("\U00020000" * 4)
    assert (caught.value.constraint, caught.value.bound, caught.value.count) == ("MAX_LENGTH", 3, 4)
    # At the 18 it makes, the length is no fault, and the profile refuses the spaces in it.
    fits = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC"), max_length=18)
    refused = refusal_of(fits, "\ufdfa")
    assert isinstance(refused, IdentifierSyntaxError) and refused.rule == "NOT_IDENTIFIER_CHARACTER"


def test_a_value_is_judged_for_its_length_before_the_profile_judges_it() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=3)
    refusal = refusal_of(fmt, "1111")
    assert isinstance(refusal, IdentifierConstraintError) and refusal.constraint == "MAX_LENGTH"
    refusal = refusal_of(fmt, "111")
    assert isinstance(refusal, IdentifierSyntaxError) and refusal.rule == "NOT_START_CHARACTER"


def test_a_lone_surrogate_is_refused_before_the_length_of_the_value() -> None:
    # The form could hide it: U+D835, U+200C, U+DC00 are no pair, and NFKC_CASEFOLD removes the
    # joiner. Neither a least nor a greatest is asked of a text that has no value.
    fmt = IdentifierFormat(
        profile=IdentifierProfile(normalization="NFKC_CASEFOLD"), min_length=2, max_length=2
    )
    for text, index in (("\ud835\u200c\udc00", 0), ("a\ud835b", 1), ("abc\ud835", 3)):
        refusal = refusal_of(fmt, text)
        assert isinstance(refusal, IdentifierSyntaxError), text
        assert refusal.index == index


CEILING = 8192


def _limit(refusal: object) -> tuple[str, int, int]:
    assert isinstance(refusal, IdentifierLimitError), refusal
    return refusal.limit, refusal.bound, refusal.index


def test_a_text_over_the_input_ceiling_is_a_limit_at_the_8193rd_code_point() -> None:
    top = IdentifierFormat(profile=IdentifierProfile(), max_length=2048)
    for text in ("a" * CEILING, "a" * (CEILING - 1)):
        assert refusal_of(top, text) is not None and not isinstance(
            refusal_of(top, text), IdentifierLimitError
        )
    assert _limit(refusal_of(top, "a" * (CEILING + 1))) == ("INPUT_LENGTH", 8192, 8192)
    assert _limit(refusal_of(top, "a" * 100_000)) == ("INPUT_LENGTH", 8192, 8192)
    with pytest.raises(IdentifierLimitError) as raised:
        top.read("a" * (CEILING + 1))
    assert (raised.value.limit, raised.value.bound, raised.value.index) == (
        "INPUT_LENGTH",
        8192,
        8192,
    )
    assert top.try_read("a" * (CEILING + 1)) is None
    assert not top.is_valid("a" * (CEILING + 1))
    assert isinstance(raised.value, IdentifierParserError)


def test_the_input_ceiling_is_no_multiple_of_the_greatest_length_and_no_option_moves_it() -> None:
    for greatest in (1, 256, 2048):
        fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=greatest)
        assert _limit(refusal_of(fmt, "a" * (CEILING + 1))) == ("INPUT_LENGTH", 8192, 8192)
        # At the ceiling it is the greatest length that refuses, and not the ceiling.
        at = refusal_of(fmt, "a" * CEILING)
        assert isinstance(at, IdentifierConstraintError) and at.constraint == "MAX_LENGTH"
    # And with a least, which is judged on the value after the ceiling.
    least = IdentifierFormat(profile=IdentifierProfile(), min_length=2048, max_length=2048)
    assert isinstance(refusal_of(least, "a" * CEILING), IdentifierConstraintError)
    assert _limit(refusal_of(least, "a" * (CEILING + 1)))[0] == "INPUT_LENGTH"


def test_the_input_ceiling_counts_the_text_before_its_form_and_in_code_points() -> None:
    folding = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC_CASEFOLD"))
    # 8,191 soft hyphens and a letter are read, and 8,192 and a letter are not.
    assert folding.read("\u00ad" * (CEILING - 1) + "A") == "a"
    assert _limit(refusal_of(folding, "\u00ad" * CEILING + "A")) == ("INPUT_LENGTH", 8192, 8192)
    # A text that its form makes short is over the ceiling, and one that its form makes long is not
    # for that: 8,192 of U+0301 are under it whatever NFD does, and U+FDFA is 18 in NFKC.
    compat = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC"), max_length=2048)
    far = refusal_of(compat, "\ufdfa" * CEILING)
    assert isinstance(far, IdentifierConstraintError) and far.constraint == "MAX_LENGTH"
    assert _limit(refusal_of(compat, "\ufdfa" * (CEILING + 1)))[2] == 8192
    # A character is one code point whatever its octets, and a lone surrogate is one.
    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=2048)
    for character in ("a", "\u00e9", "\u4e00", "\U00020000", LONE):
        assert not isinstance(refusal_of(fmt, character * CEILING), IdentifierLimitError)
        assert _limit(refusal_of(fmt, character * (CEILING + 1))) == ("INPUT_LENGTH", 8192, 8192)


def test_the_input_ceiling_is_judged_before_a_lone_surrogate_and_before_the_form() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC_CASEFOLD"))
    assert _limit(refusal_of(fmt, LONE + "a" * CEILING)) == ("INPUT_LENGTH", 8192, 8192)
    assert _limit(refusal_of(fmt, "a" * CEILING + LONE)) == ("INPUT_LENGTH", 8192, 8192)
    # Under it, the lone surrogate is refused for itself.
    first = refusal_of(fmt, LONE + "a" * (CEILING - 1))
    assert isinstance(first, IdentifierSyntaxError) and first.rule == "NOT_START_CHARACTER"
    last = refusal_of(fmt, "a" * (CEILING - 1) + LONE)
    assert isinstance(last, IdentifierSyntaxError) and last.index == CEILING - 1
    # The text's own length is asked, whatever the value would be: a text that is no identifier.
    assert _limit(refusal_of(fmt, "1" * (CEILING + 1))) == ("INPUT_LENGTH", 8192, 8192)


def test_the_input_ceiling_is_the_ranges_and_its_index_is_into_the_whole_text() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=2048)
    text = "-" * 5 + "a" * (CEILING + 1) + "-" * 5
    assert _limit(refusal_of(fmt, text, 5, 5 + CEILING + 1)) == (
        "INPUT_LENGTH",
        8192,
        5 + CEILING,
    )
    assert _limit(refusal_of(fmt, text, 4, 5 + CEILING + 1)) == (
        "INPUT_LENGTH",
        8192,
        4 + CEILING,
    )
    assert _limit(refusal_of(fmt, text, 0)) == ("INPUT_LENGTH", 8192, CEILING)
    # A part of the larger text at the ceiling is not over it, though the whole is.
    at = refusal_of(fmt, text, 5, 5 + CEILING)
    assert isinstance(at, IdentifierConstraintError)
    assert not isinstance(refusal_of(fmt, text, 6, 6 + CEILING), IdentifierLimitError)
    # A character of four octets is one code point of the range, and so is a lone surrogate.
    for character in ("\U0001f600", LONE):
        wide = "-" + character * (CEILING + 1)
        assert _limit(refusal_of(fmt, wide, 1)) == ("INPUT_LENGTH", 8192, 1 + CEILING)
        assert not isinstance(refusal_of(fmt, wide, 1, 1 + CEILING), IdentifierLimitError)


MARK = "\u0301"
STARTER = "q"


def _marks(refusal: object) -> tuple[str, int, int]:
    assert isinstance(refusal, IdentifierLimitError), refusal
    assert refusal.limit == "MARKS_IN_A_ROW"
    return refusal.limit, refusal.bound, refusal.index


def test_more_than_30_marks_in_a_row_is_a_limit_at_the_first_of_the_run() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(continue_base="ID"))
    assert fmt.read(STARTER + MARK * 30) == STARTER + MARK * 30
    assert _marks(refusal_of(fmt, STARTER + MARK * 31)) == ("MARKS_IN_A_ROW", 30, 1)
    assert _marks(refusal_of(fmt, STARTER + MARK * 31 + "a")) == ("MARKS_IN_A_ROW", 30, 1)
    # Only the first run that passes 30 is the refusal, and a run of 30 before it is none.
    text = "a" + MARK * 30 + "b" + MARK * 31
    assert _marks(refusal_of(fmt, text)) == ("MARKS_IN_A_ROW", 30, 32)
    with pytest.raises(IdentifierLimitError) as raised:
        fmt.read(STARTER + MARK * 31)
    assert (raised.value.limit, raised.value.bound, raised.value.index) == ("MARKS_IN_A_ROW", 30, 1)
    assert fmt.try_read(STARTER + MARK * 31) is None
    assert not fmt.is_valid(STARTER + MARK * 31)
    # A text that begins with the marks is refused at 0.
    assert _marks(refusal_of(fmt, MARK * 31)) == ("MARKS_IN_A_ROW", 30, 0)


def test_a_mark_is_a_character_of_category_mn_mc_or_me_and_u_ff9e_and_u_ff9f() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(continue_base="ID"))
    # A nonspacing mark, a spacing mark, an enclosing mark, and the two half-width marks.
    for mark in ("\u0301", "\u0903", "\u20dd", "\uff9e", "\uff9f", "\u034f", "\ufe0f"):
        assert unicodedata.category(mark) in {"Mn", "Mc", "Me", "Lm"}, mark
        assert _marks(refusal_of(fmt, "a" + mark * 31)) == ("MARKS_IN_A_ROW", 30, 1), mark
        assert not isinstance(refusal_of(fmt, "a" + mark * 30), IdentifierLimitError), mark
    # The three kinds are one run.
    mixed = "a" + ("\u0301\u0903\u20dd" * 11)[:31]
    assert _marks(refusal_of(fmt, mixed))[2] == 1
    # Anything else ends a run: a letter, a digit, a space, a symbol, a control, U+FFFD.
    for ender in ("b", "1", " ", "+", "\x01", "\ufffd", "\u309b"):
        text = "a" + (MARK * 20 + ender) * 3
        assert not isinstance(refusal_of(fmt, text), IdentifierLimitError), repr(ender)
    # An unassigned code point is none.
    assert unicodedata.category("\u0378") == "Cn"
    assert not isinstance(refusal_of(fmt, "a" + (MARK * 20 + "\u0378") * 3), IdentifierLimitError)


def test_a_default_ignorable_that_is_no_mark_neither_counts_nor_ends_a_run() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(continue_base="ID"))
    for ignorable in ("\u00ad", "\u200c", "\u200d", "\u2060", "\u3164", "\U000e0001"):
        assert unicodedata.category(ignorable) not in {"Mn", "Mc", "Me"}, ignorable
        # 20 marks, the ignorable, and 11 more: one run of 31, whose first mark is the first.
        text = "a" + MARK * 20 + ignorable + MARK * 11
        assert _marks(refusal_of(fmt, text)) == ("MARKS_IN_A_ROW", 30, 1), repr(ignorable)
        # Many of them between runs of 15 count nothing, and 30 marks are read.
        spread = "a" + (MARK * 15 + ignorable * 40) + MARK * 15
        assert not isinstance(refusal_of(fmt, spread), IdentifierLimitError), repr(ignorable)
        # Ignorables alone make no run, however many.
        assert not isinstance(refusal_of(fmt, "a" + ignorable * 3000), IdentifierLimitError), repr(
            ignorable
        )
    # One that opens a run neither starts it: the run is counted from the first mark.
    text = "a\u00ad" + MARK * 31
    assert _marks(refusal_of(fmt, text))[2] == 2


def test_marks_in_a_row_are_judged_under_every_form_and_before_it() -> None:
    text = "a" + MARK * 31
    for form in ("NONE", "ASCII_CASEFOLD", "NFC", "NFD", "NFKC", "NFKD", "NFKC_CASEFOLD"):
        fmt = IdentifierFormat(profile=IdentifierProfile(continue_base="ID", normalization=form))
        assert _marks(refusal_of(fmt, text)) == ("MARKS_IN_A_ROW", 30, 1), form
        assert not isinstance(refusal_of(fmt, "a" + MARK * 30), IdentifierLimitError), form
    # The count is of the text as written. U+0344 is one mark, two non-starters, and 16 of them are
    # read, whose NFD holds 32 marks in a row; NFKC_CASEFOLD takes out U+034F and each counts.
    nfd = IdentifierFormat(profile=IdentifierProfile(continue_base="ID", normalization="NFD"))
    assert not isinstance(refusal_of(nfd, STARTER + "\u0344" * 16), IdentifierLimitError)
    folding = IdentifierFormat(
        profile=IdentifierProfile(continue_base="ID", normalization="NFKC_CASEFOLD")
    )
    assert _marks(refusal_of(folding, "a" + "\u034f" * 31)) == ("MARKS_IN_A_ROW", 30, 1)
    # The form that would compose the marks away does not take them from the count.
    assert _marks(refusal_of(folding, "a" + "\u0301\u034f" * 16))[2] == 1


def test_marks_in_a_row_follow_the_ceiling_and_a_lone_surrogate_and_precede_the_rest() -> None:
    fmt = IdentifierFormat(
        profile=IdentifierProfile(normalization="NFKC_CASEFOLD"), min_length=3, max_length=3
    )
    run = "a" + MARK * 31
    # The input ceiling first, wherever the run stands.
    assert _limit(refusal_of(fmt, run + "a" * CEILING)) == ("INPUT_LENGTH", 8192, 8192)
    assert _marks(refusal_of(fmt, "a" * (CEILING - len(run)) + run))[2] == CEILING - len(run) + 1
    # A lone surrogate before the run, after it and between its marks, whatever the run.
    for text in (LONE + run, run + LONE, "a" + MARK * 15 + LONE + MARK * 16):
        refusal = refusal_of(fmt, text)
        assert isinstance(refusal, IdentifierSyntaxError), repr(text)
    first = refusal_of(fmt, run + LONE)
    assert isinstance(first, IdentifierSyntaxError) and first.rule == "NOT_IDENTIFIER_CHARACTER"
    assert first.index == len(run)
    # Before the value's length and the profile.
    assert _marks(refusal_of(fmt, run)) == ("MARKS_IN_A_ROW", 30, 1)
    assert _marks(refusal_of(fmt, "1" + MARK * 31)) == ("MARKS_IN_A_ROW", 30, 1)
    assert _marks(refusal_of(fmt, "\u200c" + MARK * 31)) == ("MARKS_IN_A_ROW", 30, 1)


def test_marks_in_a_row_are_counted_in_the_range_and_the_index_is_into_the_whole_text() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(continue_base="ID"))
    text = "-" * 5 + "a" + MARK * 31 + "-" * 5
    assert _marks(refusal_of(fmt, text, 5, 5 + 32)) == ("MARKS_IN_A_ROW", 30, 6)
    assert _marks(refusal_of(fmt, text, 0)) == ("MARKS_IN_A_ROW", 30, 6)
    # A range that cuts the run short is under the limit, and the marks beyond it are not read.
    assert not isinstance(refusal_of(fmt, text, 5, 5 + 31), IdentifierLimitError)
    assert not isinstance(refusal_of(fmt, text, 7), IdentifierLimitError)
    assert _marks(refusal_of(fmt, text, 6))[2] == 6


def test_a_text_of_ascii_or_with_no_run_reads_as_it_did() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(continue_base="ID"), max_length=2048)
    assert fmt.read("a" * 2048) == "a" * 2048
    assert fmt.read("\u00e9" * 2048) == "\u00e9" * 2048
    assert fmt.is_valid(("a" + MARK * 30) * 60)


def test_the_default_length_is_256_and_the_upper_bound_is_2048() -> None:
    assert DEFAULT.max_length == 256 and DEFAULT.min_length == 0
    assert DEFAULT.is_valid("a" * 256) and not DEFAULT.is_valid("a" * 257)
    top = IdentifierFormat(profile=IdentifierProfile(), max_length=2048)
    assert top.is_valid("a" * 2048) and not top.is_valid("a" * 2049)
    assert IdentifierFormat(profile=IdentifierProfile(), max_length=256) == DEFAULT
    assert IdentifierFormat(profile=IdentifierProfile(), min_length=0) == DEFAULT
    assert (
        IdentifierFormat(profile=IdentifierProfile(), min_length=None, max_length=None) == DEFAULT
    )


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
def test_lengths_that_make_no_format_are_refused(options: dict[str, Any], error: type) -> None:
    with pytest.raises(error):
        IdentifierFormat(profile=IdentifierProfile(), **options)


def test_a_format_is_made_of_a_profile_by_keyword_alone() -> None:
    with pytest.raises(TypeError):
        IdentifierFormat(profile="a")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        IdentifierFormat(IdentifierProfile())  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        IdentifierFormat(profile=IdentifierProfile(), max_length=5, x=1)  # type: ignore[call-arg]
    # No profile is the standard one: UAX #31's default identifier in NFC.
    assert IdentifierFormat().profile == IdentifierProfile()
    assert IdentifierFormat(profile=None) == IdentifierFormat.STANDARD


@pytest.mark.parametrize("bad", [None, 1, b"a", ["a"]])
def test_a_text_that_is_no_str_is_a_type_error(bad: Any) -> None:
    def value(text: str, pos: int, endpos: int, identifier: str) -> str:
        return identifier

    calls: list[Any] = [
        DEFAULT.read,
        DEFAULT.try_read,
        DEFAULT.read_str,
        DEFAULT.try_read_str,
        DEFAULT.is_valid,
        DEFAULT.write,
        DEFAULT.is_writable,
        lambda text: DEFAULT.read_value(text, value),
        lambda text: DEFAULT.try_read_value(text, value),
    ]
    for call in calls:
        with pytest.raises(TypeError):
            call(bad)


@pytest.mark.parametrize("bad", [None, 1.5, "1", True])
def test_a_range_that_is_no_int_is_a_type_error(bad: Any) -> None:
    with pytest.raises(TypeError):
        DEFAULT.read("abc", bad)
    with pytest.raises(TypeError):
        DEFAULT.read("abc", 0, bad)
    with pytest.raises(TypeError):
        DEFAULT.is_writable("abc", bad)
    with pytest.raises(TypeError):
        DEFAULT.is_writable("abc", 0, bad)


def test_a_format_is_one_by_its_options_and_pickles_and_copies_by_them() -> None:
    a = IdentifierFormat(profile=IdentifierProfile(medial="-"), max_length=10)
    b = IdentifierFormat(
        profile=IdentifierProfile(medial="-", start_base="XID"), min_length=0, max_length=10
    )
    assert a == b and hash(a) == hash(b) and repr(a) == repr(b)
    assert a != DEFAULT and a != IdentifierFormat(profile=IdentifierProfile(medial="-"))
    assert repr(DEFAULT) == "IdentifierFormat()"
    assert "max_length=10" in repr(a) and "min_length" not in repr(a)
    for remade in (pickle.loads(pickle.dumps(a)), copy.copy(a), copy.deepcopy(a)):
        assert remade == a and hash(remade) == hash(a) and repr(remade) == repr(a)
    with pytest.raises(AttributeError):
        a.max_length = 5  # type: ignore[misc]
    with pytest.raises(AttributeError):
        a.other = 5
    with pytest.raises(TypeError, match="cannot be subclassed"):

        class Own(IdentifierFormat):  # type: ignore[misc]
            pass


def test_a_pickle_of_a_format_made_by_hand_is_judged_by_its_constructor() -> None:
    remake, arguments = DEFAULT.__reduce__()
    assert isinstance(remake, functools.partial) and remake.func is IdentifierFormat
    assert (remake.args, remake.keywords, arguments) == ((), {}, ())
    for given in (
        {"max_length": 0},
        {"min_length": 5, "max_length": 3},
        {"max_length": 2049},
        {"profile": "profile"},
        {"read_refusal": object()},
    ):
        forged = _Forged(functools.partial(IdentifierFormat, **given), ())
        with pytest.raises((ValueError, TypeError)):
            pickle.loads(pickle.dumps(forged))


def test_a_joiner_in_a_value_is_judged_by_its_context() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile())
    arabic = "\u0628\u200c\u064e\u0628"
    refusal = refusal_of(fmt, "a\u200cb")
    assert isinstance(refusal, IdentifierSyntaxError)
    if HOST_IS_15_0:
        # Neither joiner is XID_Continue in Unicode 15.0, so none is read in any context.
        assert (refusal.rule, refusal.index) == ("NOT_IDENTIFIER_CHARACTER", 1)
        assert not fmt.is_valid(arabic)
    else:
        assert (refusal.rule, refusal.index) == ("JOINER_OUT_OF_CONTEXT", 1)
        assert fmt.read(arabic) == arabic


def test_a_format_with_a_least_length_keeps_it_through_a_pickle_and_a_copy() -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(medial="-"), min_length=3, max_length=100)
    assert (fmt.min_length, fmt.max_length) == (3, 100)
    assert fmt != IdentifierFormat(profile=IdentifierProfile(medial="-"), max_length=100)
    assert "min_length=3" in repr(fmt) and "max_length=100" in repr(fmt)
    for remade in (pickle.loads(pickle.dumps(fmt)), copy.copy(fmt), copy.deepcopy(fmt)):
        assert remade == fmt and hash(remade) == hash(fmt) and repr(remade) == repr(fmt)
        assert (remade.min_length, remade.max_length) == (3, 100)
        assert remade.profile == fmt.profile
        refused = refusal_of(remade, "ab")
        assert isinstance(refused, IdentifierConstraintError)
        assert (refused.constraint, refused.bound) == ("MIN_LENGTH", 3)
        assert refusal_of(remade, "a" * 101) is not None and remade.is_valid("abc")
