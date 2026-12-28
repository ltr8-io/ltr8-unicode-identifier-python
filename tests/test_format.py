"""
The format as a caller meets it: a refusal of its own and what it is handed, the quiet reads that
raise nothing, the value function, the write rule, and a binding made by shape alone.
"""

import inspect
import pickle
import random
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from types import FrameType
from typing import Any, get_type_hints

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
from tests import LONE

_LIBRARY = str(Path(inspect.getfile(IdentifierFormat)).parent)
NFKC_CASEFOLD = IdentifierProfile(normalization="NFKC_CASEFOLD")


class Caught(Exception):
    """A caller's own refusal, which holds what it was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    """A refusal of the caller's, of a read or of a write, which counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    def syntax(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("syntax", *handed)

    def length(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("length", *handed)

    def limit(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("limit", *handed)


def _caught(call: Callable[[], object]) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    return caught.value.handed


def _name(text: str, pos: int, endpos: int, identifier: str) -> str:
    return identifier


def test_the_members_of_a_format_are_these() -> None:
    public = sorted(name for name in dir(IdentifierFormat) if not name.startswith("_"))
    assert public == [
        "DEFAULT_READ_REFUSAL",
        "DEFAULT_WRITE_REFUSAL",
        "ReadRefusal",
        "STANDARD",
        "WriteRefusal",
        "is_valid",
        "is_writable",
        "max_length",
        "min_length",
        "profile",
        "read",
        "read_str",
        "read_value",
        "try_read",
        "try_read_str",
        "try_read_value",
        "write",
    ]
    assert IdentifierFormat() == IdentifierFormat.STANDARD
    assert IdentifierFormat.STANDARD.profile == IdentifierProfile()
    assert (IdentifierFormat.STANDARD.min_length, IdentifierFormat.STANDARD.max_length) == (0, 256)


def test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why() -> None:
    refusal = Refusal()
    fmt = IdentifierFormat(profile=NFKC_CASEFOLD, max_length=4, read_refusal=refusal)
    reads: list[Callable[..., object]] = [
        fmt.read,
        fmt.read_str,
        lambda text, *rest: fmt.read_value(text, _name, *rest),
    ]
    text = "--1ab--"
    for read in reads:
        # The text in the form already: no value is handed.
        handed = _caught(partial(read, text, 2, 5))
        assert handed[0] == "syntax" and handed[1] is text
        assert handed[2:] == (2, 5, fmt, "NOT_START_CHARACTER", 2, None, None)
        # The form changed the range: the value it made, and the index in it.
        changed = "x\u00c5-"
        handed = _caught(partial(read, changed, 0, 99))
        assert handed[1] is changed
        assert handed[2:] == (0, 3, fmt, "NOT_IDENTIFIER_CHARACTER", 2, "x\u00e5-", 2)
        # The form shortened the text before the fault: the index in the text is past the index in
        # the value.
        shorter = "--e\u0301\u00c5!"
        handed = _caught(partial(read, shorter, 2))
        assert handed[1] is shorter
        assert handed[2:] == (2, 6, fmt, "NOT_IDENTIFIER_CHARACTER", 5, "\u00e9\u00e5!", 2)
        # A range the form empties: the empty value, at its start.
        hyphens = "a\u00ad\u00adb"
        handed = _caught(partial(read, hyphens, 1, 3))
        assert handed[2:] == (1, 3, fmt, "EMPTY", 1, "", 0)
        # A lone surrogate is refused before any form, and has no value.
        lone = "A" + LONE
        handed = _caught(partial(read, lone))
        assert handed[2:] == (0, 2, fmt, "NOT_IDENTIFIER_CHARACTER", 1, None, None)
        # The length of the value, its count and the bound.
        long = "ABCDE"
        handed = _caught(partial(read, long))
        assert handed == ("length", long, 0, 5, fmt, "MAX_LENGTH", 5, 4)
        marks = "a" + "\u0301" * 31
        handed = _caught(partial(read, marks))
        assert handed == ("limit", marks, 0, 32, fmt, "MARKS_IN_A_ROW", 30, 1)
        ceiling = "a" * 9000
        handed = _caught(partial(read, ceiling, 5))
        assert handed == ("limit", ceiling, 5, 9000, fmt, "INPUT_LENGTH", 8192, 5 + 8192)
    assert refusal.calls == 24
    least = IdentifierFormat(min_length=3, read_refusal=refusal)
    assert _caught(lambda: least.read("e\u0301")) == (
        "length",
        "e\u0301",
        0,
        2,
        least,
        "MIN_LENGTH",
        1,
        3,
    )


def test_a_write_refusal_is_handed_the_text_and_the_length_none() -> None:
    refusal = Refusal()
    fmt = IdentifierFormat(profile=NFKC_CASEFOLD, max_length=4, write_refusal=refusal)
    text = "x\u00c5-"
    assert _caught(lambda: fmt.write(text)) == (
        "syntax",
        text,
        fmt,
        "NOT_IDENTIFIER_CHARACTER",
        2,
        "x\u00e5-",
        2,
    )
    handed = _caught(lambda: fmt.write(text))
    assert handed[1] is text
    assert _caught(lambda: fmt.write("ABCDE")) == ("length", fmt, "MAX_LENGTH", 5, 4)
    marks = "a" + "\u0301" * 31
    assert _caught(lambda: fmt.write(marks)) == ("limit", marks, fmt, "MARKS_IN_A_ROW", 30, 1)
    assert refusal.calls == 4

    # A refused write answers nothing, and a written text is a plain str.
    class Mine(str):
        __slots__ = ()

    written = fmt.write(Mine("Ab"))
    assert type(written) is str and written == "Ab"


def test_the_library_refusals_hold_nothing_of_the_text() -> None:
    secret = "SECRET\u00c5-"
    calls: list[Callable[[], object]] = [
        lambda: IdentifierFormat(profile=NFKC_CASEFOLD).read(secret),
        lambda: IdentifierFormat(profile=NFKC_CASEFOLD).write(secret),
        lambda: IdentifierFormat(max_length=3).read("SECRET"),
        lambda: IdentifierFormat(max_length=3).write("SECRET"),
        lambda: IdentifierFormat.STANDARD.read_value("SECRET" + "\u0301" * 31, _name),
    ]
    for call in calls:
        refused = (IdentifierSyntaxError, IdentifierConstraintError, IdentifierLimitError)
        with pytest.raises(refused) as caught:
            call()
        error = caught.value
        assert "SECRET" not in str(error) and "SECRET" not in repr(error)
        assert all(type(arg) in {str, int} for arg in error.args)
        assert "SECRET" not in repr(error.args)
        assert error.__context__ is None and error.__cause__ is None
    read = IdentifierFormat.DEFAULT_READ_REFUSAL
    one = read.syntax("ab", 0, 2, IdentifierFormat.STANDARD, "EMPTY", 0, None, None)
    two = read.syntax("other", 1, 3, IdentifierFormat.STANDARD, "EMPTY", 0, "", 0)
    assert one.args == two.args and isinstance(one, IdentifierSyntaxError)
    write = IdentifierFormat.DEFAULT_WRITE_REFUSAL
    length = write.length(IdentifierFormat.STANDARD, "MAX_LENGTH", 300, 256)
    assert isinstance(length, IdentifierConstraintError)
    assert (length.constraint, length.bound) == ("MAX_LENGTH", 256)


@contextmanager
def _no_exception_raised() -> Iterator[None]:
    # Every exception raised in a frame of Python is an event of the tracer, caught or not. The
    # frames held are this library's; ltr8-unicode-units' are its own.
    raised: list[str] = []

    def trace(frame: FrameType, event: str, argument: Any) -> Any:
        if event == "exception" and frame.f_code.co_filename.startswith(_LIBRARY):
            raised.append(f"{argument[0].__name__} in {frame.f_code.co_name}")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(before)
    assert raised == []


def test_a_quiet_read_and_the_check_call_no_refusal_and_raise_nothing() -> None:
    refusal = Refusal()
    texts = ["1a", "", "a" * 300, "a" + LONE, "a" + "\u0301" * 31, "a" * 9000, "x\u00c5-", "\u00ad"]
    for profile in (IdentifierProfile(), NFKC_CASEFOLD, IdentifierProfile(medial="-")):
        fmt = IdentifierFormat(profile=profile, read_refusal=refusal, write_refusal=refusal)
        for text in texts:
            with _no_exception_raised():
                assert fmt.try_read(text) is None
                assert fmt.try_read_str(text) is None
                assert fmt.try_read_value(text, _name) is None
                assert fmt.is_valid(text) is False
                assert fmt.is_writable(text) is False
                assert fmt.is_writable("$" + text + "$", 1, 1 + len(text)) is False
    assert refusal.calls == 0


def test_the_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none() -> (
    None
):
    calls: list[tuple[object, ...]] = []

    def value(text: str, pos: int, endpos: int, identifier: str) -> int:
        calls.append((text, pos, endpos, identifier))
        return len(identifier)

    fmt = IdentifierFormat(profile=NFKC_CASEFOLD)
    text = "--Stra\u00dfe--"
    assert fmt.read_value(text, value, 2, 8) == 7
    assert calls == [(text, 2, 8, "strasse")]
    assert calls[0][0] is text
    calls.clear()
    # The range is held to the text, as re.Pattern.match holds it, before the function sees it.
    whole = "Stra\u00dfe"
    assert fmt.read_value(whole, value) == 7
    assert fmt.try_read_value(whole, value, -5, 99) == 7
    assert fmt.read_value(whole, value, 1, 99) == 6
    assert calls == [(whole, 0, 6, "strasse"), (whole, 0, 6, "strasse"), (whole, 1, 6, "trasse")]
    calls.clear()
    with pytest.raises(IdentifierSyntaxError):
        fmt.read_value("1a", value)
    assert fmt.try_read_value("1a", value) is None
    assert not fmt.is_valid("1a")
    assert calls == []

    def nothing(text: str, pos: int, endpos: int, identifier: str) -> None:
        return None

    for read in (fmt.read_value, fmt.try_read_value):
        with pytest.raises(TypeError, match=r"^the value function answered None"):
            read("abc", nothing)

    # What the function raises is the read's own.
    def raising(text: str, pos: int, endpos: int, identifier: str) -> int:
        raise LookupError(identifier)

    with pytest.raises(LookupError):
        fmt.read_value("abc", raising)


def test_what_a_format_reads_it_writes_and_reads_again() -> None:
    random_ = random.Random(31)
    pieces = [
        "a",
        "B",
        "_",
        "-",
        "1",
        "\u00e9",
        "e\u0301",
        "\u00c5",
        "\u00df",
        "\u00ad",
        "\u0301",
        "\u0344",
        "\ufb01",
        "\u2163",
        "\u200c",
        "\u0628",
        " ",
        LONE,
    ]
    profiles = [
        IdentifierProfile(),
        NFKC_CASEFOLD,
        IdentifierProfile(medial="-"),
        IdentifierProfile(normalization="NFD"),
        IdentifierProfile(normalization="NONE"),
    ]
    checked = 0
    for _ in range(20_000):
        text = "".join(random_.choice(pieces) for _ in range(random_.randrange(0, 8)))
        fmt = IdentifierFormat(
            profile=random_.choice(profiles),
            min_length=random_.choice([None, 0, 2]),
            max_length=random_.choice([None, 3, 8]),
        )
        identifier = fmt.try_read(text)
        if identifier is None:
            assert not fmt.is_writable(text) and fmt.try_read_str(text) is None
            with pytest.raises(IdentifierParserError):
                fmt.write(text)
            continue
        checked += 1
        # The text as given goes both ways under every option.
        assert fmt.read_str(text) == fmt.write(text) == text
        assert fmt.read(fmt.write(text)) == identifier
        # The identifier is in the form, and is written as itself: no text here is long enough
        # for a form to lengthen a run of marks past the limit.
        assert fmt.write(identifier) == identifier
        assert fmt.read(identifier) == identifier
    assert checked > 3_000
    # The one exception the rule has, the owner's choice of 2026-12-16: a run of marks a form makes
    # longer. The text as given is written; the identifier is refused as the limit.
    for text, size in (("a" + "\u0344" * 30, 60), ("\ufb2d" + "\u0fb9" * 15, 33)):
        fmt = IdentifierFormat.STANDARD
        value = fmt.read(text)
        assert len(value) == size
        assert fmt.write(text) == text and fmt.is_writable(text)
        with pytest.raises(IdentifierLimitError) as caught:
            fmt.write(value)
        assert caught.value.args == ("MARKS_IN_A_ROW", 30, 1)
        assert not fmt.is_writable(value) and not fmt.is_writable("$" + value, 1)


# Cases of the hub's suite at version 3 of the case format, which the runner reads only once it
# reads that version: a text, the form, the length of its identifier, and the index at which the
# identifier is refused as ``MARKS_IN_A_ROW`` when written, or None where it is written as itself.
# The comment names the case of the text and the case of its identifier.
_WRITTEN_AGAIN = [
    # choice-marks-in-a-row.as-written.3, and .identifier-read.choice-marks-in-a-row.1
    ("q" + "\u0344" * 16, "NFC", 33, 1),
    # .three-marks.1, and identifiers-written.choice-marks-in-a-row.13: 30 marks
    ("\u0c95" + "\u0ccb" * 10, "NFD", 31, None),
    # .three-marks.2, and .identifier-read.choice-marks-in-a-row.3: 31 marks
    ("\u0c95" + "\u0ccb" * 10 + "\u0301", "NFD", 32, 1),
    # .three-marks.10, and identifiers-written.choice-marks-in-a-row.16
    ("\u0f40" + "\u0f79" * 10, "NFKC", 31, None),
    # .three-marks.12, and .identifier-read.choice-marks-in-a-row.10
    ("\u0f40" + "\u0f79" * 11, "NFKC", 34, 1),
    # .letter-after.1, and identifiers-written.choice-marks-in-a-row.23: a form that begins with
    # a mark, after the run
    ("\u0e01" + "\u0e48" * 29 + "\u0e33", "NFKC", 32, None),
    # .letter-after.2, and .identifier-read.choice-marks-in-a-row.23
    ("\u0e01" + "\u0e48" * 30 + "\u0e33", "NFKC", 33, 1),
]


@pytest.mark.parametrize(("text", "form", "size", "refused_at"), _WRITTEN_AGAIN)
def test_the_identifier_read_is_written_as_itself_or_refused_for_the_run_a_form_lengthened(
    text: str, form: Normalization, size: int, refused_at: int | None
) -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(normalization=form))
    identifier = fmt.read(text)
    assert len(identifier) == size
    assert fmt.write(text) == text
    if refused_at is None:
        assert fmt.read(identifier) == identifier
        assert fmt.write(identifier) == identifier and fmt.is_writable(identifier)
        return
    for refuse in (fmt.read, fmt.write):
        with pytest.raises(IdentifierLimitError) as caught:
            refuse(identifier)
        assert caught.value.args == ("MARKS_IN_A_ROW", 30, refused_at)
    assert not fmt.is_writable(identifier)


# Cases of version 3 refused for a length whose value a read gives with the lengths left out and a
# ``max_length`` of 2,048: written again under all the case's options, the value is refused for the
# case's constraint with the case's count (the hub's cases README, A value written again).
_LENGTH_AGAIN = [
    # choice-lengths.the-value-grown.1
    ("\u00e9", {"normalization": "NFD"}, {"max_length": 1}, "MAX_LENGTH", 1, 2),
    # choice-lengths.the-value-emptied.3
    ("a\u00ad", {"normalization": "NFKC_CASEFOLD"}, {"min_length": 2}, "MIN_LENGTH", 2, 1),
    # choice-lengths.the-value-small.2
    ("e\u0301", {}, {"min_length": 2}, "MIN_LENGTH", 2, 1),
    # choice-lengths.one-of-4.4
    ("\U00020000" * 4, {}, {"min_length": 5}, "MIN_LENGTH", 5, 4),
    # sampled.text.13
    ("\u3042\u3099a\u3042\u3099Z", {"normalization": "NFD"}, {"max_length": 5}, "MAX_LENGTH", 5, 6),
]


@pytest.mark.parametrize(
    ("text", "profile", "lengths", "constraint", "bound", "count"), _LENGTH_AGAIN
)
def test_a_value_refused_for_a_length_is_refused_so_when_written_again(
    text: str,
    profile: dict[str, Any],
    lengths: dict[str, Any],
    constraint: str,
    bound: int,
    count: int,
) -> None:
    fmt = IdentifierFormat(profile=IdentifierProfile(**profile), **lengths)
    value = IdentifierFormat(profile=IdentifierProfile(**profile), max_length=2048).read(text)
    for refuse in (fmt.read, fmt.write):
        for given in (text, value):
            with pytest.raises(IdentifierConstraintError) as caught:
                refuse(given)
            assert caught.value.args == (constraint, bound, count)
    assert not fmt.is_writable(value)


def test_a_value_of_no_identifier_is_not_written_again() -> None:
    # choice-lengths.the-value-grown.4: the form of U+FDFA holds spaces, so the read again refuses
    # the text, no read gives a value, and nothing is written again.
    fmt = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC"), max_length=17)
    with pytest.raises(IdentifierConstraintError) as caught:
        fmt.write("\ufdfa")
    assert caught.value.args == ("MAX_LENGTH", 17, 18)
    again = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC"), max_length=2048)
    with pytest.raises(IdentifierSyntaxError) as refused:
        again.read("\ufdfa")
    assert refused.value.args == ("NOT_IDENTIFIER_CHARACTER", 0)


def test_a_format_equals_another_by_its_options_and_its_refusals() -> None:
    mine = Refusal()
    assert IdentifierFormat(read_refusal=mine) == IdentifierFormat(read_refusal=mine)
    assert IdentifierFormat(read_refusal=mine) != IdentifierFormat()
    assert IdentifierFormat(read_refusal=mine) != IdentifierFormat(read_refusal=Refusal())
    assert IdentifierFormat(write_refusal=mine) != IdentifierFormat(read_refusal=mine)
    assert (
        IdentifierFormat(read_refusal=IdentifierFormat.DEFAULT_READ_REFUSAL) == IdentifierFormat()
    )
    assert IdentifierFormat(profile=IdentifierProfile()) == IdentifierFormat()
    assert hash(IdentifierFormat(max_length=256)) == hash(IdentifierFormat())
    assert repr(IdentifierFormat(max_length=9)) == "IdentifierFormat(max_length=9)"
    for refusal in (IdentifierFormat.DEFAULT_READ_REFUSAL, IdentifierFormat.DEFAULT_WRITE_REFUSAL):
        assert pickle.loads(pickle.dumps(refusal)) is refusal
    assert pickle.loads(pickle.dumps(IdentifierFormat(max_length=9))) == IdentifierFormat(
        max_length=9
    )


def test_a_refusal_lacking_a_method_makes_no_format() -> None:
    class Two:
        def syntax(self, *handed: object) -> Exception:
            return ValueError()

        def length(self, *handed: object) -> Exception:
            return ValueError()

    with pytest.raises(TypeError, match=r"^read_refusal has no method limit, which a refusal"):
        IdentifierFormat(read_refusal=Two())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"^write_refusal has no method limit, which a refusal"):
        IdentifierFormat(write_refusal=Two())  # type: ignore[arg-type]

    class NotCallable:
        syntax = length = limit = 1

    with pytest.raises(TypeError, match=r"^read_refusal has no method syntax"):
        IdentifierFormat(read_refusal=NotCallable())  # type: ignore[arg-type]


def test_a_format_is_immutable() -> None:
    fmt = IdentifierFormat()
    for name in ("profile", "max_length", "_max", "_read_refusal", "other"):
        with pytest.raises(AttributeError):
            setattr(fmt, name, 1)
        with pytest.raises(AttributeError):
            delattr(fmt, name)


# A caller that binds a field's type to one read and one write, by shape and with no table of
# names, as a serializer of a schema would.


def _bindings(fmt: IdentifierFormat) -> dict[Any, tuple[list[str], list[str]]]:
    reads: dict[Any, list[str]] = {}
    writes: dict[Any, list[str]] = {}
    for name, member in inspect.getmembers(fmt, inspect.ismethod):
        if name.startswith("_"):
            continue
        hints = get_type_hints(member)
        parameters = list(inspect.signature(member).parameters.values())
        answer = hints.get("return")
        # A quiet read answers a union with None, and the check a bool: neither is a read bound.
        shape = [p.name for p in parameters] == ["text", "pos", "endpos"]
        if shape and answer is not bool and not getattr(answer, "__args__", None):
            reads.setdefault(answer, []).append(name)
        positional = len(parameters) == 1 and parameters[0].kind is parameters[0].POSITIONAL_ONLY
        if positional and answer is str:
            writes.setdefault(hints[parameters[0].name], []).append(name)
    return {kind: (reads[kind], writes.get(kind, [])) for kind in reads}


def test_a_caller_binds_the_identifier_by_its_type_and_the_text_as_given_by_name() -> None:
    for fmt in (IdentifierFormat.STANDARD, IdentifierFormat(profile=NFKC_CASEFOLD, max_length=9)):
        bound = _bindings(fmt)
        # Two reads answer a str: the identifier, named for the library's type, is the one bound,
        # and the text as given is asked for by name.
        assert bound == {str: (["read", "read_str"], ["write"])}
        read = getattr(fmt, bound[str][0][0])
        write = getattr(fmt, bound[str][1][0])
        assert read(write("Ab")) == fmt.read("Ab")

        # The caller's own type, through the value function given at the read.
        class Name:
            def __init__(self, identifier: str) -> None:
                self.identifier = identifier

        def read_name(text: str, fmt: IdentifierFormat = fmt) -> Name:
            return fmt.read_value(text, lambda t, p, e, identifier: Name(identifier))

        def write_name(name: Name, fmt: IdentifierFormat = fmt) -> str:
            return fmt.write(name.identifier)

        name = read_name("abc")
        assert read_name(write_name(name)).identifier == name.identifier == "abc"


def test_one_format_reads_and_writes_in_many_threads_at_once() -> None:
    fmt = IdentifierFormat(profile=NFKC_CASEFOLD, max_length=12)
    texts = [f"Stra\u00dfe{n}" for n in range(200)] + ["1a", "a" * 13]

    def both(text: str) -> tuple[object, object, bool]:
        return fmt.try_read(text), fmt.try_read_str(text), fmt.is_writable(text)

    alone = [both(text) for text in texts]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in range(5):
            assert list(pool.map(both, texts)) == alone
