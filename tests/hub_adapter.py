"""
ltr8-unicode-identifier's adapter to the reader of its hub's suite (``tests/hub/``): the one place
the library's names meet the suite's. ``tests/test_hub_suite.py`` runs the shared tests through it.
"""

import re
import unicodedata
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import ltr8.unicode_identifier as package
from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierProfile,
    IdentifierSyntaxError,
    IncoherentProfileError,
)
from tests.hub.suite import (
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Handed,
    Json,
    Listing,
    Options,
    PortRefusal,
    Read,
    Shape,
    Write,
    WriteText,
)

ROOT = Path(__file__).resolve().parent.parent
# The one pin, the line of scripts/fetch-references.sh that the hub's scripts/check-ucd.sh reads.
_PINS = re.findall(
    r'^HUB_PIN="([0-9a-f]{40})"$',
    (ROOT / "scripts" / "fetch-references.sh").read_text(encoding="utf-8"),
    re.MULTILINE,
)
assert len(_PINS) == 1, "scripts/fetch-references.sh states no one HUB_PIN"
PIN = _PINS[0]
_LARGEST = 2**53 - 1

# The host's version of Unicode: on 15.0, U+200C and U+200D are no XID_Continue, and the cases the
# hub's capability ``joiners`` marks are declared (The capabilities).
HOST = unicodedata.unidata_version
HOST_IS_15_0 = HOST == "15.0.0"
JOINED = frozenset({"\u200c", "\u200d"})


# The shapes of the README.


def _int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _text(value: Any) -> bool:
    return type(value) is str


def _one_of(*names: str) -> Shape:
    return lambda value: type(value) is str and value in names


_BASES = ("XID", "ID", "ASCII", "NONE")
_FORMS = ("NONE", "NFC", "NFD", "NFKC", "NFKD", "NFKC_CASEFOLD", "ASCII_CASEFOLD")
_PROFILE_OPTIONS = (
    "start_base",
    "continue_base",
    "start_add",
    "continue_add",
    "medial",
    "exclude",
    "normalization",
)
_LENGTHS = frozenset({"min_length", "max_length"})
# The README's reasons, each of which names an index; the two limits are reasons too.
_LIMITS = frozenset({"INPUT_LENGTH", "MARKS_IN_A_ROW"})
_REASONS = dict.fromkeys(
    (
        "EMPTY",
        "NOT_START_CHARACTER",
        "JOINER_OUT_OF_CONTEXT",
        "MEDIAL_AFTER_MEDIAL",
        "NOT_IDENTIFIER_CHARACTER",
        "MEDIAL_AT_END",
        *sorted(_LIMITS),
    ),
    True,
)

LISTING = Listing(
    options={
        "start_base": _one_of(*_BASES),
        "continue_base": _one_of(*_BASES),
        "start_add": _text,
        "continue_add": _text,
        "medial": _text,
        "exclude": _text,
        "normalization": _one_of(*_FORMS),
        "min_length": _int,
        "max_length": _int,
    },
    reasons=_REASONS,
    constraints=_LENGTHS,
    value=_text,
    # The options the README's table gives a value where a case does not set them.
    defaults=frozenset({"start_base", "continue_base", "normalization", *_LENGTHS}),
    # The lengths count the value, what the form makes of the text (The options).
    value_lengths=_LENGTHS,
    limits=_LIMITS,
)


# The values.


def _fields(value: Any) -> Json:
    """The identifier as a case states it; an ``AssertionError`` of what is no identifier."""
    if type(value) is not str:
        raise AssertionError(f"a {type(value).__name__}, and not a str")
    return value


# The reads.

_ANSWERED = object()


def _value_function(calls: Calls) -> tuple[Any, ...]:
    def value(*parts: Any) -> object:
        calls.append(parts)
        return _ANSWERED

    return (value,)


def _through_value(result: Any, calls: Calls) -> Json:
    """The identifier the value function was handed, once, after the text and its range."""
    if result is not _ANSWERED or len(calls) != 1 or len(calls[0]) != 4:
        raise AssertionError(f"the value function was called {len(calls)} times")
    return _fields(calls[0][3])


def _through_str(result: Any, calls: Calls) -> Json:
    if type(result) is not str:
        raise AssertionError(f"read_str answered a {type(result).__name__}")
    return result


def _as_given(accepted: Json, text: str) -> Json:
    return text


_HANDED = Handed(4, (0, 1, 2))

READS = (
    Read("read", "raising", answer=lambda v, c: _fields(v)),
    Read("try_read", "quiet", answer=lambda v, c: _fields(v)),
    Read("is_valid", "whether"),
    # Whether the write would write the text, of a range too: the write takes none, so the write
    # of a text asks the check of the whole text, and this asks it of every form a read is.
    Read("is_writable", "whether"),
    # The value function is handed the text given, the range read, and the identifier.
    Read("read_value", "raising", _value_function, answer=_through_value, handed=_HANDED),
    Read("try_read_value", "quiet", _value_function, answer=_through_value, handed=_HANDED),
    Read("read_str", "raising", answer=_through_str, expected=_as_given),
    Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
)


# The format.


def make(options: Options | None, callers: Any) -> IdentifierFormat:
    """The format of a case's options: the profile of its profile's options, and its lengths."""
    given = dict(options or {})
    profile = {name: given.pop(name) for name in _PROFILE_OPTIONS if name in given}
    if callers is not None:
        given |= {"read_refusal": callers.read, "write_refusal": callers.write}
    return IdentifierFormat(profile=IdentifierProfile(**profile), **given)


def _handed(side: str, method: str, handed: Mapping[str, Any]) -> PortRefusal:
    """What the library handed the reader's caller refusal, as the reader holds a refusal."""
    if method == "syntax":
        return PortRefusal("syntax", handed["rule"], index=handed["index"])
    if method == "length":
        return PortRefusal(
            "constraint", handed["constraint"], count=handed["count"], bound=handed["bound"]
        )
    if method == "limit":
        return PortRefusal("limit", handed["limit"], index=handed["index"], bound=handed["bound"])
    raise AssertionError(f"no refusal of the library is handed to {method}")


def _read_again(options: Options) -> Options:
    """A text refused for a length, read again with neither length and the greatest ``max_length``
    (A write, A value written again)."""
    return {**options, "max_length": 2048}


def _spelling(case: Case, fields: Json) -> str | None:
    """A write of an identifier writes it as it is."""
    return fields if type(fields) is str else None


def _held(fields: Json, value: Any) -> tuple[Any, ...] | None:
    return (value,)


def _joiners(case: Case) -> bool:
    """The hub's ``joiners``: a U+200C or U+200D in the text, of a base that holds them where the
    host's Unicode does, under a form that keeps them (The capabilities)."""
    options = case.options or {}
    return (
        case.input is not None
        and bool(JOINED & set(case.input))
        and options.get("continue_base", "XID") in ("XID", "ID")
        and options.get("normalization", "NFC") != "NFKC_CASEFOLD"
    )


FORMAT = FormatAdapter(
    listing=LISTING,
    factory="IdentifierFormat",
    make=make,
    reads=READS,
    # A value read again, of a text refused for a length, is an identifier, written as a text.
    writes=(Write("write", _held, "is_writable"),),
    write_text=WriteText("write", "is_writable"),
    standard=("STANDARD", IdentifierFormat.STANDARD),
    protocols=(IdentifierFormat.ReadRefusal, IdentifierFormat.WriteRefusal),
    handed=_handed,
    options_refusal=(ValueError, TypeError, IncoherentProfileError),
    fields=_fields,
    read_again=_read_again,
    reads_octets=False,
    # The default's U+00A7 is a character of four cases of properties
    # (properties.neither-first.12, properties.neither.12, properties.id-other-first.35 and
    # properties.id-other.35), so U+203B is in its place. A lone surrogate ends the text after the
    # range, so that a read that looks past the range's end for one, which the format refuses at
    # its first, answers otherwise; the default has none after the range.
    around=("\u203b\U0001f40d", "\u00b6\U0001f980\udb40"),
    spelling=_spelling,
    held_length=lambda fmt: fmt.max_length,
    refusal_class={
        "syntax": IdentifierSyntaxError,
        "constraint": IdentifierConstraintError,
        "limit": IdentifierLimitError,
    },
    hidden_parts=lambda case: [case.input] if case.input else [],
    unasked={
        "profile": "an option, held through the format the case's options make",
        "min_length": "an option, as profile",
        "max_length": "an option, as profile",
        "STANDARD": "asked as the format of no option, beside the one made of none",
        "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is asked",
        "DEFAULT_WRITE_REFUSAL": "the same, of a write",
        "ReadRefusal": "the protocol of the reader's caller refusal of a read",
        "WriteRefusal": "the protocol of the reader's caller refusal of a write",
    },
)


def _refusal(thrown: BaseException) -> PortRefusal | None:
    """The library's refusal as the reader holds it."""
    if type(thrown) is IdentifierSyntaxError:
        return PortRefusal("syntax", thrown.rule, index=thrown.index)
    if type(thrown) is IdentifierConstraintError:
        return PortRefusal("constraint", thrown.constraint, count=thrown.count, bound=thrown.bound)
    if type(thrown) is IdentifierLimitError:
        return PortRefusal("limit", thrown.limit, index=thrown.index, bound=thrown.bound)
    return None


# The figures at the pin, of a host past Unicode 15.0: the cases judged, and each entry point's
# questions over them.
COUNTS = Counts(
    run=2_182,
    skipped={"octets": 296},
    asked={
        "IdentifierFormat": 108,
        "IdentifierFormat with the reader's refusals": 108,
        "by IdentifierFormat": 87_140,
        "by IdentifierFormat with the reader's refusals": 87_140,
        "by STANDARD": 16_020,
        "is_valid(a range of a str in its own characters)": 4_515,
        "is_valid(a range of a str)": 4_529,
        "is_valid(a range of a str beside lone surrogates)": 4_529,
        "is_valid(str)": 4_529,
        "is_valid(a str whose methods lie)": 4_529,
        "is_writable": 4_529,
        "is_writable again": 97,
        "is_writable(a range of a str in its own characters)": 4_515,
        "is_writable(a range of a str)": 4_529,
        "is_writable(a range of a str beside lone surrogates)": 4_529,
        "is_writable(str)": 4_529,
        "is_writable(a str whose methods lie)": 4_529,
        "read again": 68,
        "read again, nothing read": 24,
        "read(a range of a str in its own characters)": 4_515,
        "read(a range of a str)": 4_529,
        "read(a range of a str beside lone surrogates)": 4_529,
        "read(str)": 4_529,
        "read(a str whose methods lie)": 4_529,
        "read_str(a range of a str in its own characters)": 4_515,
        "read_str(a range of a str)": 4_529,
        "read_str(a range of a str beside lone surrogates)": 4_529,
        "read_str(str)": 4_529,
        "read_str(a str whose methods lie)": 4_529,
        "read_value(a range of a str in its own characters)": 4_515,
        "read_value(a range of a str)": 4_529,
        "read_value(a range of a str beside lone surrogates)": 4_529,
        "read_value(str)": 4_529,
        "read_value(a str whose methods lie)": 4_529,
        "try_read(a range of a str in its own characters)": 4_515,
        "try_read(a range of a str)": 4_529,
        "try_read(a range of a str beside lone surrogates)": 4_529,
        "try_read(str)": 4_529,
        "try_read(a str whose methods lie)": 4_529,
        "try_read_str(a range of a str in its own characters)": 4_515,
        "try_read_str(a range of a str)": 4_529,
        "try_read_str(a range of a str beside lone surrogates)": 4_529,
        "try_read_str(str)": 4_529,
        "try_read_str(a str whose methods lie)": 4_529,
        "try_read_value(a range of a str in its own characters)": 4_515,
        "try_read_value(a range of a str)": 4_529,
        "try_read_value(a range of a str beside lone surrogates)": 4_529,
        "try_read_value(str)": 4_529,
        "try_read_value(a str whose methods lie)": 4_529,
        "write": 4_529,
        "write again": 97,
    },
)
# A host of 15.0, where the cases joiners marks are declared.
COUNTS_15_0 = Counts(
    run=2_071,
    skipped={"joiners": 111, "octets": 296},
    asked={
        "IdentifierFormat": 108,
        "IdentifierFormat with the reader's refusals": 108,
        "by IdentifierFormat": 82_478,
        "by IdentifierFormat with the reader's refusals": 82_478,
        "by STANDARD": 12_450,
        "is_valid(a range of a str in its own characters)": 4_208,
        "is_valid(a range of a str)": 4_222,
        "is_valid(a range of a str beside lone surrogates)": 4_222,
        "is_valid(str)": 4_222,
        "is_valid(a str whose methods lie)": 4_222,
        "is_writable": 4_222,
        "is_writable again": 97,
        "is_writable(a range of a str in its own characters)": 4_208,
        "is_writable(a range of a str)": 4_222,
        "is_writable(a range of a str beside lone surrogates)": 4_222,
        "is_writable(str)": 4_222,
        "is_writable(a str whose methods lie)": 4_222,
        "read again": 68,
        "read again, nothing read": 24,
        "read(a range of a str in its own characters)": 4_208,
        "read(a range of a str)": 4_222,
        "read(a range of a str beside lone surrogates)": 4_222,
        "read(str)": 4_222,
        "read(a str whose methods lie)": 4_222,
        "read_str(a range of a str in its own characters)": 4_208,
        "read_str(a range of a str)": 4_222,
        "read_str(a range of a str beside lone surrogates)": 4_222,
        "read_str(str)": 4_222,
        "read_str(a str whose methods lie)": 4_222,
        "read_value(a range of a str in its own characters)": 4_208,
        "read_value(a range of a str)": 4_222,
        "read_value(a range of a str beside lone surrogates)": 4_222,
        "read_value(str)": 4_222,
        "read_value(a str whose methods lie)": 4_222,
        "try_read(a range of a str in its own characters)": 4_208,
        "try_read(a range of a str)": 4_222,
        "try_read(a range of a str beside lone surrogates)": 4_222,
        "try_read(str)": 4_222,
        "try_read(a str whose methods lie)": 4_222,
        "try_read_str(a range of a str in its own characters)": 4_208,
        "try_read_str(a range of a str)": 4_222,
        "try_read_str(a range of a str beside lone surrogates)": 4_222,
        "try_read_str(str)": 4_222,
        "try_read_str(a str whose methods lie)": 4_222,
        "try_read_value(a range of a str in its own characters)": 4_208,
        "try_read_value(a range of a str)": 4_222,
        "try_read_value(a range of a str beside lone surrogates)": 4_222,
        "try_read_value(str)": 4_222,
        "try_read_value(a str whose methods lie)": 4_222,
        "write": 4_222,
        "write again": 97,
    },
)

_OTHER = "a question of the library beside its format, which no case states"

ADAPTER = Adapter(
    hub="ltr8-unicode-identifier",
    pin=PIN,
    root=ROOT,
    formats={"identifier": FORMAT},
    # The figures at the pin, of a host past 15.0 and of one of 15.0.
    counts=COUNTS_15_0 if HOST_IS_15_0 else COUNTS,
    package=package,
    set_aside={
        "IdentifierParserError": "the base of the format's refusals",
        "IdentifierProfile": "the profile the adapter makes of a case's options",
        "IdentifierValue": "the protocol of a value function, which the reader gives",
        "IncoherentProfileError": "the refusal of a profile's options, held as one of the options",
        "Base": "a type of the names start_base and continue_base hold",
        "Constraint": "a type of the names a constraint refusal holds",
        "Limit": "a type of the names a limit refusal holds",
        "Normalization": "a type of the names normalization holds",
        "Rule": "a type of the names a syntax refusal holds",
        "JoiningType": "a type of the names joining_type answers",
        "RestrictionLevel": "a type of the names of UTS #39's levels",
        "UnicodeVersion": "a type of the names of the versions carried",
        "RESTRICTION_LEVELS": "the levels in order, " + _OTHER,
        "UNICODE_VERSIONS": "the versions carried, " + _OTHER,
        "ZWJ": "a character, " + _OTHER,
        "ZWNJ": "a character, " + _OTHER,
        "Collision": "a value of UTS #39's questions, " + _OTHER,
        "ConfusableScope": "the same",
        "Unicode": "the object of one version, the way in to UTS #39, " + _OTHER,
        "Violation": "a profile's refusal of a text as it stands, " + _OTHER,
        "is_default_ignorable": _OTHER,
        "is_id_continue": _OTHER,
        "is_id_start": _OTHER,
        "is_normalized": _OTHER,
        "is_pattern_whitespace": _OTHER,
        "is_virama": _OTHER,
        "is_whitespace": _OTHER,
        "is_xid_continue": _OTHER,
        "is_xid_start": _OTHER,
        "joiner_permitted": _OTHER,
        "joining_type": _OTHER,
        "normalize": _OTHER,
        "restricts_characters": _OTHER,
        "restricts_scripts": _OTHER,
        "script_named": _OTHER,
        "script_of": _OTHER,
    },
    refusal_classes={
        "syntax": (IdentifierSyntaxError,),
        "constraint": (IdentifierConstraintError,),
        "limit": (IdentifierLimitError,),
    },
    refusal=_refusal,
    refusal_fields={
        "rule": "name",
        "constraint": "name",
        "limit": "name",
        "index": "figure",
        "count": "figure",
        "bound": "bound",
    },
    declared={
        "octets": "its format reads a str, and no octets",
        **(
            {"joiners": "U+200C and U+200D are no XID_Continue on a host of Unicode 15.0"}
            if HOST_IS_15_0
            else {}
        ),
    },
    own={"joiners": _joiners},
    # The README's sections the reader does not read by their headings: what each asks.
    sections={
        "The format": "the one format, and the order a text is judged in, asked through every"
        " case; a case of no option asked of the format made of none and of STANDARD",
        "The reasons": "its table of the reasons, read and held to the listing, and each reason"
        " and index asked through every case refused",
        "The value": "the identifier compared code point by code point, by the reader, in every"
        " accepted case",
        "A write": "the write of the text of every case with an input, and the read again and"
        " write again of each text refused for a length, asked by the reader; the identifier read"
        " written, asked through the cases of identifiers-written and of"
        " choice-marks-in-a-row.identifier-read",
        "The options": "its table of the options, read and held to the listing; a refusal of the"
        " options asked through each case of options refused, a profile refused when it is made",
        "The version of Unicode": "its rule asked through declared, joiners on a host of 15.0,"
        " and the run on each Python of the CI. What is left out is held by the port's own tests:"
        " U+0628, U+200C, U+064E, U+0628 by"
        " test_unicode.py::test_a_joiner_is_permitted_in_the_contexts_of_uts_39 and"
        " test_reads.py::test_a_joiner_in_a_value_is_judged_by_its_context; an option of the"
        " wrong type by test_profile.py::test_an_option_that_is_none_is_refused,"
        " test_reads.py::test_a_text_that_is_no_str_is_a_type_error and"
        " ::test_a_range_that_is_no_int_is_a_type_error,"
        " test_format.py::test_a_refusal_lacking_a_method_makes_no_format and"
        " test_errors.py::test_an_error_made_by_hand_or_by_a_pickle_is_judged; a format of no"
        " profile by test_reads.py::test_a_format_is_made_of_a_profile_by_keyword_alone; a range"
        " of a larger text by test_reads.py::"
        "test_it_reads_a_range_and_an_index_is_into_the_whole_text;"
        " a value of the caller's own by test_format.py::"
        "test_the_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none;"
        " the words of a message by test_errors.py::test_a_syntax_error_has_a_rule_and_an_index,"
        " ::test_a_constraint_error_has_a_constraint_a_bound_and_a_count and"
        " ::test_a_limit_error_has_a_limit_a_bound_and_an_index. A character that only some of"
        " the five versions assign is asked by the hub's comparison of ports, and no test here",
        "Allowed differences": "the allowance of a greatest length of 0 as one not set, which"
        " this port does not take: the three cases are asked as stated",
        "The choices": "the choices, asked through their cases",
        "How the answers are worked out": "how the hub's tools work the answers out, which asks"
        " a port nothing",
        "Disputed cases": "no case is disputed, and the reader reads none",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
    unicode_ceiling="18.0",
)
