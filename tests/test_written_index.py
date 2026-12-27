"""
Where the form changed a text, a refusal's index is into the text that the caller wrote: the start
of the character whose form holds the one refused, in each form. The value and the index into it are
the caller's to ask for, of ``normalize`` and ``violation``, and the tests hold the index to them.
"""

import json
import pickle
import random
from typing import NamedTuple, get_args

import pytest

from ltr8.unicode_identifier import (
    IdentifierFormat,
    IdentifierProfile,
    IdentifierSyntaxError,
    Normalization,
    Rule,
    _written,
    normalize,
)
from ltr8.unicode_identifier._forms import apply
from ltr8.unicode_identifier._written import SHRINK, written_index
from tests import refusal_of

FORMS: tuple[Normalization, ...] = get_args(Normalization)
SEED = 0x1DE471F1E5


class Refused(NamedTuple):
    """A text refused in a form, and what is asked of the caller's side of it."""

    form: Normalization
    text: str
    rule: Rule
    where: int
    value: str
    value_index: int


NIC: Rule = "NOT_IDENTIFIER_CHARACTER"

# The rows of the Java's ``WrittenIndexTest.REFUSED``, with each index in code points.
REFUSED = [
    # A decomposed sequence composes, and a run that composes is refused at its start.
    Refused("NFC", "e\u0301!", NIC, 2, "\u00e9!", 1),
    Refused("NFC", "a=\u0338", NIC, 1, "a\u2260", 1),
    Refused("NFC", "\U00020000e\u0301!", NIC, 3, "\U00020000\u00e9!", 2),
    # The form of the prefix to U+0304 is longer than the form of the run, U+1E38.
    Refused("NFC", "L\u0304\u0323!", NIC, 3, "\u1e38!", 1),
    Refused("NFD", "\u00e9!", NIC, 1, "e\u0301!", 2),
    Refused("NFD", "a\u2260", NIC, 1, "a=\u0338", 1),
    Refused("NFD", "\U00020000\u00e9!", NIC, 2, "\U00020000e\u0301!", 3),
    # U+FDFA is 18 code points in a compatibility form, the fourth of them a space.
    Refused("NFKC", "a\ufdfa!", NIC, 1, "a" + normalize("NFKC", "\ufdfa") + "!", 4),
    Refused("NFKC", "\ufb01!", NIC, 1, "fi!", 2),
    Refused("NFKC", "\U0001d400!", NIC, 1, "A!", 1),
    Refused("NFKD", "a\ufdfa!", NIC, 1, "a" + normalize("NFKD", "\ufdfa") + "!", 4),
    Refused("NFKD", "\u00e9!", NIC, 1, "e\u0301!", 2),
    Refused("NFKD", "\U0001d400!", NIC, 1, "A!", 1),
    # A default ignorable that the form deletes is passed over, to the character after it.
    Refused("NFKC_CASEFOLD", "a\u00ad!", NIC, 2, "a!", 1),
    Refused("NFKC_CASEFOLD", "a\u00ad\u00ad!", NIC, 3, "a!", 1),
    Refused("NFKC_CASEFOLD", "\u0130!", NIC, 1, "i\u0307!", 2),
    Refused("NFKC_CASEFOLD", "\u00df!", NIC, 1, "ss!", 2),
    Refused("NFKC_CASEFOLD", "\U0001d400!", NIC, 1, "a!", 1),
    Refused("NFKC_CASEFOLD", "\ufdfa", NIC, 0, normalize("NFKC_CASEFOLD", "\ufdfa"), 3),
    Refused("NFKC_CASEFOLD", "1\u00ad", "NOT_START_CHARACTER", 0, "1", 0),
    Refused("ASCII_CASEFOLD", "AB!", NIC, 2, "ab!", 2),
    Refused("ASCII_CASEFOLD", "A\U0001d400!", NIC, 2, "a\U0001d400!", 2),
    # A text that the form empties has no character refused, and is refused at its start.
    Refused("NFKC_CASEFOLD", "\u00ad\u00ad", "EMPTY", 0, "", 0),
]


def _format(form: Normalization, **options: object) -> IdentifierFormat:
    profile = IdentifierProfile(normalization=form)
    return IdentifierFormat(profile=profile, **options)  # type: ignore[arg-type]


def _raised(
    fmt: IdentifierFormat, text: str, pos: int = 0, endpos: int = 1 << 30
) -> tuple[Rule, int]:
    with pytest.raises(IdentifierSyntaxError) as raised:
        fmt.read_identifier(text, pos, endpos)
    return raised.value.rule, raised.value.index


def _answered(
    fmt: IdentifierFormat, text: str, pos: int = 0, endpos: int = 1 << 30
) -> tuple[Rule, int]:
    refusal = refusal_of(fmt, text, pos, endpos)
    assert isinstance(refusal, IdentifierSyntaxError), refusal
    return refusal.rule, refusal.index


def _value_index(form: Normalization, value: str) -> int:
    """The index into the value that the profile finds, as a caller asks of ``violation``."""
    found = IdentifierProfile(normalization=form).violation(value)
    assert found is not None
    return found.index or 0


def _comes_back(form: Normalization, text: str, index: int, value_index: int) -> list[str]:
    """
    What is wrong with ``index`` as the index into ``text`` of the character written that ``form``
    makes the value's at ``value_index``: it starts a character, the form of the text before it is
    the value's up to no further than ``value_index``, and the form of the text to the end of the
    run it starts, which is the character unless the form composes or reorders it with what
    follows, is the value's past ``value_index``.
    """
    value = normalize(form, text)
    if not 0 <= index < len(text):
        return [f"{index} starts no character of the text"]
    wrong: list[str] = []
    before = normalize(form, text[:index])
    if not value.startswith(before) or len(before) > value_index:
        wrong.append(f"the form of the text before {index} is not the value's to {value_index}")
    end = index
    while True:
        end += 1
        through = normalize(form, text[:end])
        if value.startswith(through):
            break
    if len(through) <= value_index:
        wrong.append(f"the character at {index} makes no more of the value than to {len(through)}")
    return wrong


@pytest.mark.parametrize("row", REFUSED, ids=lambda row: f"{row.form}-{row.rule}-{row.where}")
def test_a_refusal_in_the_form_is_at_the_character_written_that_it_came_from(row: Refused) -> None:
    fmt = _format(row.form)
    text = row.text
    larger = "{" + text + "}"
    to = 1 + len(text)
    assert _raised(fmt, text) == (row.rule, row.where)
    assert _answered(fmt, text) == (row.rule, row.where)
    assert _raised(fmt, larger, 1, to) == (row.rule, row.where + 1)
    assert _answered(fmt, larger, 1, to) == (row.rule, row.where + 1)
    assert normalize(row.form, text) == row.value
    assert _value_index(row.form, row.value) == row.value_index or row.rule == "EMPTY"
    if row.rule != "EMPTY":
        assert _comes_back(row.form, text, row.where, row.value_index) == []


def test_the_rows_hold_every_form_but_none() -> None:
    assert {row.form for row in REFUSED} == set(FORMS) - {"NONE"}


@pytest.mark.parametrize("form", [form for form in FORMS if form != "NONE"])
def test_the_longest_value_is_refused_at_its_last_character(form: Normalization) -> None:
    # The form changes the text: each composes A and U+030A, decomposes U+00C5 or folds A, and the
    # forms that decompose are given U+00C5 alone, which each makes two.
    fmt = _format(form, max_length=2048)
    text = "\u00c5" * 1023 + "a!" if form in ("NFD", "NFKD") else "A\u030a\u00c5" * 682 + "a!"
    value = normalize(form, text)
    # The text or the value is 2,048 code points, the most that a fmt holds.
    assert max(len(text), len(value)) == 2048 and len(value) <= 2048
    assert _raised(fmt, text) == (NIC, len(text) - 1)
    assert _value_index(form, value) == len(value) - 1


def test_a_long_run_that_the_form_makes_as_one_is_answered_by_its_start() -> None:
    # The longest a fmt puts in a form, of 30 marks, included. U+0338 is reordered before every
    # U+0301 and composes = into U+2260; and a profile that excludes U+0301 refuses the first of
    # them once U+0323, of a lower class, is reordered before them all.
    nfc = _format("NFC", max_length=2048)
    composed = "a=" + "\u0301" * 29 + "\u0338"
    assert _raised(nfc, composed) == (NIC, 1)
    assert normalize("NFC", composed) == "a\u2260" + "\u0301" * 29
    no_acute = IdentifierFormat(profile=IdentifierProfile(exclude="\u0301"), max_length=2048)
    reordered = "q" + "\u0301" * 15 + "\u0323" * 15
    assert _raised(no_acute, reordered) == (NIC, 1)
    assert normalize("NFC", reordered) == "q" + "\u0323" * 15 + "\u0301" * 15


def test_the_form_of_a_longer_prefix_can_be_shorter() -> None:
    assert normalize("NFC", "L\u0304") == "L\u0304"
    assert normalize("NFC", "L\u0304\u0323") == "\u1e38"


# Characters that the forms move, compose, expand, fold or delete, and that the profiles refuse:
# combining marks of several classes, Hangul jamo, compatibility characters, default ignorables,
# characters that fold, supplementary characters, and letters that the marks compose with.
POOL = [
    *(0x0300, 0x0301, 0x0302, 0x0304, 0x0306, 0x0307, 0x0308, 0x030A, 0x0313, 0x0323, 0x0327),
    *(0x0328, 0x0338, 0x0342, 0x0345, 0x05B0, 0x0F71, 0x0F72, 0x0F80, 0x0B3E, 0x0B47, 0x0CC6),
    *(0x0CD5, 0x1100, 0x1161, 0x11A8, 0xAC00, 0x1112, 0x1175, 0xFDFA, 0x3316, 0xFB01, 0x2460),
    *(0xFF21, 0x00BD, 0x2126, 0x212B, 0x1E9B, 0x00AD, 0x200B, 0x200C, 0x200D, 0x034F, 0xFE0F),
    *(0x2060, 0x03A3, 0x03C3, 0x03C2, 0x00DF, 0x0130, 0x1E9E, 0x212A, 0x01C4, 0x1D400, 0x20000),
    *(0x11099, 0x110BA, 0x1F600, 0x10400, 0x1D15E, ord("A"), ord("Z"), ord("a"), ord("e")),
    *(ord("L"), ord("l"), ord("R"), ord("r"), ord("q"), ord("o"), ord("u"), 0x03B1, 0x03C9),
    *(0x03B9, 0x00C5, 0x00E9),
]
# Characters that each profile refuses wherever they stand.
REFUSED_ANYWHERE = [ord(c) for c in "! -$="] + [0x2260, 0x00A0]
# Of the pool, characters that an identifier in NFC may hold after its first, so that a refusal
# comes late.
ADMITTED = [
    *(0x0300, 0x0301, 0x0302, 0x0304, 0x0306, 0x0307, 0x0308, 0x030A, 0x0313, 0x0323, 0x0327),
    *(0x0328, 0x0338, 0x0342, 0x0345, 0x05B0, 0x0F71, 0x0F72, 0x0F80, 0x0B3E, 0x0B47, 0x0CC6),
    *(0x0CD5, 0x1100, 0x1161, 0x11A8, 0xAC00, 0x1112, 0x1175, 0x03A3, 0x03C3, 0x03C2, 0x00DF),
    *(0x0130, 0x1E9E, 0x212A, 0x01C4, 0x1D400, 0x20000, 0x11099, 0x110BA, 0x10400, ord("A")),
    *(ord("Z"), ord("a"), ord("e"), ord("L"), ord("l"), ord("R"), ord("r"), ord("q"), ord("o")),
    *(ord("u"), 0x03B1, 0x03C9, 0x03B9, 0x00C5, 0x00E9),
]


def _random_text(rng: random.Random) -> str:
    """
    A text of up to 300 code points: half of them from the pool, with digits and refused
    characters among a few, and half a letter and characters from ``ADMITTED``, with one refused
    character in its last quarter.
    """
    length = 1 + rng.randrange(20 if rng.random() < 0.5 else 300)
    if rng.random() < 0.5:
        found = []
        for _ in range(length):
            dice = rng.randrange(40)
            if dice == 0:
                found.append(rng.choice(REFUSED_ANYWHERE))
            elif dice == 1:
                found.append(ord("0") + rng.randrange(10))
            else:
                found.append(rng.choice(POOL))
        return "".join(map(chr, found))
    refused = length - 1 - rng.randrange(length // 4 + 1)
    found = [ord("a")]
    for i in range(1, length):
        found.append(rng.choice(REFUSED_ANYWHERE) if i == refused else rng.choice(ADMITTED))
    return "".join(map(chr, found))


def test_the_forms_of_prefixes_are_what_the_bisection_assumes() -> None:
    # A prefix whose form is the value's ends a segment, so the form of every longer prefix begins
    # with it; and the form of a prefix is never more than SHRINK longer than that of a longer
    # prefix that is the value's.
    rng = random.Random(SEED)
    prefixes = 0
    most_shrunk = 0
    # The random texts seldom make a form shrink, so the one that does is held among them.
    texts = [_random_text(rng) for _ in range(300)] + ["L\u0304\u0323", "xL\u0304\u0323!"]
    for text in texts:
        for form in FORMS:
            value = normalize(form, text)
            forms = [normalize(form, text[:k]) for k in range(len(text) + 1)]
            last = ""
            for each in forms:
                assert each.startswith(last), (form, [ord(c) for c in text])
                if value.startswith(each):
                    last = each
            shortest_later = 1 << 30
            for each in reversed(forms):
                most_shrunk = max(most_shrunk, len(each) - shortest_later)
                if value.startswith(each):
                    shortest_later = min(shortest_later, len(each))
            prefixes += len(forms)
    assert most_shrunk == 1 <= SHRINK, f"a prefix's form shrinks by {most_shrunk}"
    assert prefixes > 150_000, f"{prefixes} prefixes"


def _scan_of_every_prefix(form: Normalization, text: str, value: str, value_index: int) -> int:
    """
    The index that the bisection must answer: the last boundary whose prefix's form is the value's
    and no longer than ``value_index``, scanned prefix by prefix up to the first whose form is the
    value's and longer.
    """
    start = 0
    for end in range(1, len(text) + 1):
        prefix = normalize(form, text[:end])
        if value.startswith(prefix):
            if len(prefix) > value_index:
                return start
            start = end
    return start


def _profiles() -> list[IdentifierProfile]:
    return [
        IdentifierProfile(),
        IdentifierProfile(exclude="\u0301\u0338"),
        IdentifierProfile(start_base="ASCII", continue_base="ASCII"),
    ]


def test_a_random_text_is_refused_where_the_scan_of_every_prefix_refuses_it() -> None:
    rng = random.Random(SEED)
    rounds = 1_000
    counts = {"read": 0, "refused": 0, "changed": 0, "late": 0}
    for _ in range(rounds):
        text = _random_text(rng)
        for form in FORMS:
            value = normalize(form, text)
            for base in _profiles():
                profile = IdentifierProfile(
                    start_base=base.start_base,
                    continue_base=base.continue_base,
                    exclude=base.exclude,
                    normalization=form,
                )
                fmt = IdentifierFormat(profile=profile, max_length=2_048)
                refusal = refusal_of(fmt, text)
                if refusal is None:
                    counts["read"] += 1
                    continue
                assert isinstance(refusal, IdentifierSyntaxError), (form, [ord(c) for c in text])
                larger = "{" + text + "}"
                other = refusal_of(fmt, larger, 1, 1 + len(text))
                assert isinstance(other, IdentifierSyntaxError)
                assert (other.rule, other.index) == (refusal.rule, refusal.index + 1)
                counts["refused"] += 1
                if refusal.rule == "EMPTY":
                    assert refusal.index == 0
                    continue
                if value != text:
                    counts["changed"] += 1
                if refusal.index >= 50:
                    counts["late"] += 1
                found = profile.violation(value)
                value_index = (
                    refusal.index if value == text else (found.index or 0 if found else -1)
                )
                assert value == text or found is not None
                where = [ord(c) for c in text]
                assert _scan_of_every_prefix(form, text, value, value_index) == refusal.index, (
                    form,
                    where,
                )
                assert _comes_back(form, text, refusal.index, value_index) == [], (form, where)
    assert (
        counts["read"] > 500
        and counts["refused"] > 15_000
        and counts["changed"] > 10_000
        and counts["late"] > 1_000
    ), f"{rounds} rounds: {counts}"


class _Counting:
    """Counts the prefixes that the bisection puts in the form."""

    def __init__(self) -> None:
        self.calls = 0
        self.apply = apply

    def __call__(self, form: Normalization, text: str) -> str:
        self.calls += 1
        return self.apply(form, text)


def test_a_text_of_8192_code_points_puts_olog_n_prefixes_in_the_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Of the 8,192 code points of the input ceiling, all but a few are deleted by the form, so that
    # the value is within max_length 2,048 and the text is refused at its last character.
    counting = _Counting()
    monkeypatch.setattr(_written, "apply", counting)
    fmt = _format("NFKC_CASEFOLD", max_length=2_048)
    for text in (
        "a" + "\u00ad" * 8_190 + "!",
        "a\u00ad" * 1_000 + "\u00ad" * 6_000 + "a!",
        "\u0130" * 1_000 + "\u00ad" * 7_000 + "!",
    ):
        counting.calls = 0
        assert len(text) <= 8_192
        assert _raised(fmt, text) == (NIC, len(text) - 1)
        assert counting.calls <= 16, counting.calls
    # The scan of every prefix would put 8,192 in the form.
    counting.calls = 0
    text = "a" + "\u00ad" * 8_190 + "!"
    _raised(fmt, text)
    assert counting.calls == 14, counting.calls


@pytest.mark.parametrize("form", ["NFC", "NFD", "NFKC_CASEFOLD"])
def test_a_refusal_made_over_more_of_the_text_than_a_value_holds_nothing_of_it(
    form: Normalization,
) -> None:
    text = "ZQXJV\u00e9\u0301\ufb01" * 4 + "-"
    fmt = _format(form)
    refusal = refusal_of(fmt, text)
    assert isinstance(refusal, IdentifierSyntaxError)
    assert refusal.args == (refusal.rule, refusal.index)
    assert not hasattr(refusal, "value") and not hasattr(refusal, "in_value")
    assert set(vars(refusal)) <= {"rule", "index"}
    shown = " ".join([str(refusal), repr(refusal), json.dumps(vars(refusal))]).lower()
    assert "zqxjv" not in shown and "\u00e9" not in shown
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        dumped = pickle.dumps(refusal, protocol=protocol)
        assert b"ZQXJV" not in dumped and "\u00e9".encode() not in dumped
        assert pickle.loads(dumped).args == refusal.args


def test_the_bisection_answers_the_end_of_a_text_that_the_form_leaves_alone() -> None:
    # The form is the text: every prefix is the value's, and the last character is the answer.
    assert written_index("abcd", "NFC", "abcd", 3) == 3
    assert written_index("abcd", "NFC", "abcd", 0) == 0
    assert written_index("abcd", "NFC", "abcd", 9) == 4
