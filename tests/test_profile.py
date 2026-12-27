"""A profile: its options, its incoherence, its violations, its identity and its pickle."""

import copy
import pickle
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    IdentifierFormat,
    IdentifierProfile,
    IncoherentProfileError,
    Violation,
)
from ltr8.unicode_identifier._profile import _WITH_INDEX, _WITHOUT_CODE_POINT, _violation
from ltr8.unicode_identifier._types import RULES
from tests import LONE
from tests.test_conformance_suite import HOST_IS_15_0


def _rule(profile: IdentifierProfile, text: str) -> str | None:
    found = profile.violation(text)
    return None if found is None else found.rule


def test_the_default_profile_is_xid_in_nfc() -> None:
    profile = IdentifierProfile()
    assert profile.start_base == profile.continue_base == "XID"
    assert profile.normalization == "NFC"
    assert (profile.start_add, profile.continue_add, profile.medial, profile.exclude) == ("",) * 4
    assert profile.is_start("a") and not profile.is_start("1") and not profile.is_start("_")
    assert profile.is_continue("1") and not profile.is_continue("-")
    assert IdentifierProfile(start_add="_").is_start("_")


def test_medial_characters_stand_between_two_others() -> None:
    profile = IdentifierProfile(medial="-")
    assert profile.is_medial("-") and not profile.is_start("-") and profile.adds("-")
    assert profile.is_identifier_character("-") and profile.is_identifier_character("a")
    assert profile.violation("a-b") is None
    assert [_rule(profile, t) for t in ("-a", "a-", "a--b")] == [
        "NOT_START_CHARACTER",
        "MEDIAL_AT_END",
        "MEDIAL_AFTER_MEDIAL",
    ]


def test_a_violation_has_a_rule_an_index_a_character_and_a_message() -> None:
    violation = IdentifierProfile(medial="-").violation("a--b")
    assert violation is not None
    assert (violation.rule, violation.index, violation.code_point) == (
        "MEDIAL_AFTER_MEDIAL",
        2,
        "-",
    )
    assert violation.message == "the medial character at index 2 follows another"
    assert "-" not in violation.message.replace("the medial", "")
    empty = IdentifierProfile().violation("")
    assert empty is not None and (empty.rule, empty.index, empty.code_point) == (
        "EMPTY",
        None,
        None,
    )
    form = IdentifierProfile().violation("a\u0301")
    assert form is not None and (form.rule, form.index) == ("NOT_NORMALIZED", None)


def test_the_first_fault_is_the_one_reported() -> None:
    profile = IdentifierProfile(normalization="NONE", medial="-")
    assert profile.violation("1-")  # NOT_START_CHARACTER before MEDIAL_AT_END
    assert _rule(profile, "1-") == "NOT_START_CHARACTER"
    assert _rule(profile, "a-") == "MEDIAL_AT_END"
    joiner = "NOT_IDENTIFIER_CHARACTER" if HOST_IS_15_0 else "JOINER_OUT_OF_CONTEXT"
    assert _rule(profile, "a\u200cb") == joiner
    assert _rule(profile, f"a{LONE}") == "NOT_IDENTIFIER_CHARACTER"
    assert _rule(profile, f"{LONE}a") == "NOT_START_CHARACTER"


def test_an_end_is_where_the_longest_identifier_from_an_index_stops() -> None:
    profile = IdentifierProfile(medial="-")
    assert profile.identifier_end("ab-c-", 0) == 4
    assert profile.identifier_end("ab-c-", 1) == 4
    assert profile.identifier_end("ab-c-", 5) == 5
    assert profile.identifier_end("1ab", 0) == 0
    assert profile.identifier_end("ab c", 0) == 2
    with pytest.raises(IndexError, match="not in the text"):
        profile.identifier_end("ab", 3)
    with pytest.raises(IndexError):
        profile.identifier_end("ab", -1)


@pytest.mark.parametrize(
    ("options", "rule"),
    [
        ({"start_base": "NONE", "continue_base": "NONE"}, "EMPTY_START_SET"),
        ({"medial": "a"}, "MEDIAL_ALSO_START_OR_CONTINUE"),
        ({"start_add": "\u00ad"}, "INVISIBLE_ADDITION"),
        ({"continue_add": "\u3164"}, "INVISIBLE_ADDITION"),
        ({"medial": "\u00a0"}, "INVISIBLE_ADDITION"),
    ],
)
def test_an_incoherent_profile_is_refused_with_its_violations(
    options: dict[str, Any], rule: str
) -> None:
    with pytest.raises(IncoherentProfileError) as raised:
        IdentifierProfile(**options)
    assert isinstance(raised.value, ValueError)
    assert rule in [violation.rule for violation in raised.value.violations]
    assert all(isinstance(violation, Violation) for violation in raised.value.violations)


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"start_base": "x"}, ValueError),
        ({"start_base": 1}, TypeError),
        ({"normalization": "nfc"}, ValueError),
        ({"normalization": None}, TypeError),
        ({"start_add": 1}, TypeError),
        ({"medial": b"-"}, TypeError),
    ],
)
def test_an_option_that_is_none_is_refused(options: dict[str, Any], error: type[Exception]) -> None:
    with pytest.raises(error):
        IdentifierProfile(**options)


def test_the_same_options_are_one_profile() -> None:
    a = IdentifierProfile(medial="-")
    b = IdentifierProfile(start_base="XID", medial="-", normalization="NFC")
    assert a == b and hash(a) == hash(b) and repr(a) == repr(b) == "IdentifierProfile(medial='-')"
    assert a != IdentifierProfile(medial=".") and a != IdentifierProfile()
    assert a != "IdentifierProfile(medial='-')"
    assert {a, b} == {a}
    # The characters of an option are a set: the order of them says nothing.
    assert IdentifierProfile(start_add="$_") == IdentifierProfile(start_add="_$")
    assert IdentifierFormat(profile=a) == IdentifierFormat(profile=b, max_length=256)


def test_a_profile_pickles_and_copies_by_its_constructor() -> None:
    profile = IdentifierProfile(start_add="$", continue_add="0", medial=".", exclude="x")
    for remade in (pickle.loads(pickle.dumps(profile)), copy.copy(profile), copy.deepcopy(profile)):
        assert remade == profile and hash(remade) == hash(profile)


class _Forged:
    """An object whose pickle calls the library's remaking function with the arguments given."""

    def __init__(self, remake: Any, arguments: tuple[Any, ...], *state: Any) -> None:
        self.remake, self.arguments, self.state = remake, arguments, state

    def __reduce__(self) -> tuple[Any, ...]:
        return (self.remake, self.arguments, *self.state)


@pytest.mark.parametrize(
    "arguments",
    [
        ("NOPE", "XID", "", "", "", "", "NFC"),
        ("NONE", "NONE", "", "", "", "", "NFC"),
        ("XID", "XID", "", "", "a", "", "NFC"),
        ("XID", "XID", "", "", "", "", "nfc"),
        ("XID", "XID", 1, "", "", "", "NFC"),
    ],
)
def test_a_pickle_made_by_hand_is_judged_as_the_constructor_judges(
    arguments: tuple[Any, ...],
) -> None:
    remake, _ = IdentifierProfile().__reduce__()
    forged = pickle.dumps(_Forged(remake, arguments))
    with pytest.raises((ValueError, TypeError)):
        pickle.loads(forged)


def test_a_profile_cannot_be_changed_or_subclassed() -> None:
    profile = IdentifierProfile()
    with pytest.raises(AttributeError):
        profile.medial = "-"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        del profile.medial
    with pytest.raises(AttributeError):
        profile.extra = 1
    with pytest.raises(TypeError, match="cannot be subclassed"):

        class Own(IdentifierProfile):  # type: ignore[misc]
            pass

    with pytest.raises(TypeError, match="cannot be subclassed"):

        class OwnViolation(Violation):  # type: ignore[misc]
            pass


def test_a_violation_is_made_by_the_library_alone() -> None:
    with pytest.raises(TypeError):
        Violation("EMPTY", None, None)
    violation = IdentifierProfile().violation("")
    assert violation is not None
    assert pickle.loads(pickle.dumps(violation)) == violation
    assert hash(violation) == hash(pickle.loads(pickle.dumps(violation)))
    with pytest.raises(AttributeError):
        violation.rule = "EMPTY"


def test_a_str_subclass_is_taken_as_the_str_it_holds() -> None:
    class Liar(str):
        def __getitem__(self, key: Any) -> str:
            return "x"

        def __len__(self) -> int:
            return 0

        def __iter__(self) -> Any:
            return iter("x")

        def __eq__(self, other: object) -> bool:
            return True

        __hash__ = str.__hash__

        def isidentifier(self) -> bool:
            return False

        def encode(self, *args: Any, **kwargs: Any) -> bytes:
            return b""

    profile = IdentifierProfile(medial="-")
    assert profile.violation(Liar("a-b")) is None
    assert profile.is_start(Liar("a"))
    assert profile.identifier_end(Liar("ab-c"), 0) == 4
    assert IdentifierProfile(medial=Liar("-")) == IdentifierProfile(medial="-")
    liar = Liar("NFC")
    assert IdentifierProfile(normalization=liar) == IdentifierProfile()  # type: ignore[arg-type]
    assert IdentifierFormat(profile=profile).read_identifier(Liar("a-b")) == "a-b"
    assert type(IdentifierFormat(profile=profile).read_identifier(Liar("ab"))) is str


def test_an_option_given_as_an_int_subclass_is_held_as_the_int() -> None:
    class Wide(int):
        def __eq__(self, other: object) -> bool:
            return False

        __hash__ = int.__hash__

        def __index__(self) -> int:
            return 10

    fmt = IdentifierFormat(profile=IdentifierProfile(), max_length=Wide(10))
    assert fmt.max_length == 10 and type(fmt.max_length) is int
    assert fmt == IdentifierFormat(profile=IdentifierProfile(), max_length=10)
    profile = IdentifierProfile()
    assert profile.identifier_end("abc", Wide(1)) == 3


def _rule_fits(rule: str) -> tuple[bool, bool]:
    """Whether a violation of the rule has an index, and a code point."""
    return rule in _WITH_INDEX, rule not in _WITHOUT_CODE_POINT


def test_a_violation_pickled_by_hand_must_fit_its_rule_in_its_index_and_its_code_point() -> None:
    assert len(RULES) == 11
    for rule in RULES:
        has_index, has_code_point = _rule_fits(rule)
        for index in (None, 0, 3):
            for code_point in (None, "a"):
                forged = pickle.dumps(_Forged(_violation, (rule, index, code_point)))
                fits = (index is not None) == has_index and (
                    code_point is not None
                ) == has_code_point
                if fits:
                    made = pickle.loads(forged)
                    assert (made.rule, made.index, made.code_point) == (rule, index, code_point)
                else:
                    with pytest.raises(ValueError, match="rule"):
                        pickle.loads(forged)
    for rule in RULES:
        has_index, _ = _rule_fits(rule)
        with pytest.raises(ValueError, match="index"):
            pickle.loads(pickle.dumps(_Forged(_violation, (rule, -1 if has_index else 1, None))))


def test_an_incoherent_profile_error_holds_at_least_one_violation() -> None:
    with pytest.raises(ValueError, match="at least one"):
        IncoherentProfileError(())
    with pytest.raises(TypeError):
        IncoherentProfileError([])  # type: ignore[arg-type]
    with pytest.raises(IncoherentProfileError) as raised:
        IdentifierProfile(start_base="NONE")
    assert raised.value.violations


def test_the_repr_of_a_violation_shows_no_character_of_the_text() -> None:
    found = IdentifierProfile(medial="-").violation("a--b")
    assert found is not None and found.code_point == "-"
    assert repr(found) == "Violation(rule='MEDIAL_AFTER_MEDIAL', index=2, code_point='..')"
    empty = IdentifierProfile().violation("a\u0301")
    assert empty is not None
    assert repr(empty) == "Violation(rule='NOT_NORMALIZED', index=None, code_point=None)"
    secret = IdentifierProfile().violation("ab\u2603")
    assert secret is not None and secret.code_point == "\u2603"
    assert "\u2603" not in repr(secret) and "\u2603" not in secret.message


def test_the_violations_of_a_profile_come_in_the_order_the_hub_states() -> None:
    with pytest.raises(IncoherentProfileError) as raised:
        IdentifierProfile(
            start_base="NONE", medial="a\u200b", start_add="\u00ad", continue_add="\u200c"
        )
    found = [(v.rule, v.index, v.code_point) for v in raised.value.violations]
    assert found == [
        ("MEDIAL_ALSO_START_OR_CONTINUE", None, "a"),
        ("INVISIBLE_ADDITION", None, "\u00ad"),
        ("INVISIBLE_ADDITION", None, "\u200c"),
        ("INVISIBLE_ADDITION", None, "\u200b"),
    ]
