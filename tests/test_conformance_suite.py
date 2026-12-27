"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``HUB_PIN`` of
``scripts/fetch-references.sh`` names, which that script brings into ``.references/``.

``run_suite`` asks every case of a suite of the library and reports what it asked and what failed.
The test of the real suite and the tests that plant a wrong answer both go through it. A suite that
is not fetched, or is of another commit, fails. ``LTR8_HUB_UNICODE_IDENTIFIER`` names a checkout of
the hub to read in place of ``.references/``, so that a change of the suite is tried before the pin
moves, and a copy with wrong answers planted in it is shown to fail.
"""

import ast
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierProfile,
    IdentifierSyntaxError,
    normalize,
)
from ltr8.unicode_identifier import _format as format_module
from tests import LONE, refusal_of
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoFormat,
    Refused,
    Shape,
    read_suite,
    text_value,
)

ROOT = Path(__file__).resolve().parent.parent
HOST_IS_15_0 = unicodedata.unidata_version == "15.0.0"
HUB = "LTR8_HUB_UNICODE_IDENTIFIER"

# The cases of each file at the commit pinned, from the hub's table of the families, so that a
# moved pin shows what it brings.
FAMILIES = {
    "choice-ceiling.json": 38,
    "choice-lengths.json": 101,
    "choice-marks-in-a-row.json": 342,
    "choice-octets.json": 257,
    "choice-surrogates.json": 39,
    "first-fault.json": 27,
    "forms.json": 238,
    "joiners.json": 107,
    "long-runs.json": 98,
    "no-joiners.json": 11,
    "options.json": 108,
    "profiles.json": 160,
    "properties.json": 466,
    "sampled.json": 60,
    "shapes.json": 85,
    "values.json": 74,
}
TOTAL = 2_211
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"joiners": 110, "lone_surrogates": 55, "octets": 296}
# The port reads a ``str``, so it lacks ``octets``. On a host of Unicode 15.0, where U+200C and
# U+200D are no ``XID_Continue``, it lacks ``joiners`` as well.
DECLARED: frozenset[str] = frozenset({"octets", "joiners"} if HOST_IS_15_0 else {"octets"})
SKIPPED = {"octets": 296} | ({"joiners": 110} if HOST_IS_15_0 else {})
# The cases that state a length below 0, which an unsigned integer could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = 6
FORMS_OF_THE_SUITE = {"identifier": 2_211}

# What the hub's README says of the format.

_LARGEST = 2**53 - 1
# The limits the hub's README lists, by reason, with each figure. A text over one is refused as a
# limit, which this port raises as an ``IdentifierLimitError``, and an index is into the text.
LIMITS = {"INPUT_LENGTH": 8192, "MARKS_IN_A_ROW": 30}
_REASONS = {
    "EMPTY": True,
    "NOT_START_CHARACTER": True,
    "JOINER_OUT_OF_CONTEXT": True,
    "MEDIAL_AFTER_MEDIAL": True,
    "NOT_IDENTIFIER_CHARACTER": True,
    "MEDIAL_AT_END": True,
}
BASES = ("XID", "ID", "ASCII", "NONE")
FORMS = ("NONE", "NFC", "NFD", "NFKC", "NFKD", "NFKC_CASEFOLD", "ASCII_CASEFOLD")
TEXT_OPTIONS = ("start_add", "continue_add", "medial", "exclude")
LENGTH_OPTIONS = ("min_length", "max_length")


def _is_int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _is_text(value: Any) -> bool:
    """A text value: a string, or the code points of one with a lone surrogate."""
    if isinstance(value, str):
        return not any(0xD800 <= ord(c) < 0xE000 for c in value)
    return (
        isinstance(value, list)
        and all(type(c) is int and 0 <= c <= 0x10FFFF for c in value)
        and any(0xD800 <= c < 0xE000 for c in value)
    )


def _one_of(*names: str) -> Shape:
    return lambda value: isinstance(value, str) and value in names


FORMAT = Format(
    value=_is_text,
    options={
        "start_base": _one_of(*BASES),
        "continue_base": _one_of(*BASES),
        "start_add": _is_text,
        "continue_add": _is_text,
        "medial": _is_text,
        "exclude": _is_text,
        "normalization": _one_of(*FORMS),
        "min_length": _is_int,
        "max_length": _is_int,
    },
    reasons={**_REASONS, **dict.fromkeys(LIMITS, True)},
    constraints=frozenset(LENGTH_OPTIONS),
    defaults=frozenset({"max_length"}),
    reads=True,
    writes=False,
)
FORMATS = {"identifier": FORMAT}

# What the library answers, as the suite states it.


def _format(options: Mapping[str, Any]) -> IdentifierFormat:
    """The format that the options are, as the library takes them: a text is a ``str``."""
    given: dict[str, Any] = {
        name: text_value(value) if name in TEXT_OPTIONS else value
        for name, value in options.items()
        if name not in LENGTH_OPTIONS
    }
    lengths = {name: options[name] for name in LENGTH_OPTIONS if name in options}
    return IdentifierFormat(profile=IdentifierProfile(**given), **lengths)


def marks_of(case: Case) -> frozenset[str]:
    """What the case asks that a port may lack: the contract's marks, and the hub's ``joiners``."""
    marks = set(case.capabilities)
    options = case.options
    if (
        case.text is not None
        and ("\u200c" in case.text or "\u200d" in case.text)
        and options.get("continue_base", "XID") in ("XID", "ID")
        and options.get("normalization", "NFC") != "NFKC_CASEFOLD"
    ):
        marks.add("joiners")
    return frozenset(marks)


# A case is asked of its text alone, and of its text in a larger one whose characters on either side
# would change the answer if they were read, and whose length in UTF-8 is not its length.
_BEFORE = "\u00e9_$-\u0301"
_AFTER = f"-$\U0001f600{LONE}"

Read = Callable[..., Any]


def _broken(error: IdentifierConstraintError) -> tuple[object, ...]:
    """A length refusal, with its count and its bound, each compared exactly."""
    count = error.count
    if type(count) is not int:
        return ("raised", f"a length refusal of no count: {count!r}")
    return ("broken", error.constraint, count, error.bound)


def count_of(case: Case) -> int:
    """
    The code points of the value that the case's form makes of its text: the figure a length bound
    judges, and so the count of a length refusal, of a read and of a write. The suite states no
    count until version 3 of the case format, so the runner works it out. The four forms of UAX #15
    are the host's ``unicodedata``; ``NONE`` changes nothing, and ``ASCII_CASEFOLD`` lowers one
    letter to one; ``NFKC_CASEFOLD`` has no form in the host, and is the library's ``normalize``,
    whose values the suite's cases of that form state.
    """
    assert case.text is not None
    form = case.options.get("normalization", "NFC")
    if form in ("NONE", "ASCII_CASEFOLD"):
        return len(case.text)
    if form == "NFKC_CASEFOLD":
        return len(normalize("NFKC_CASEFOLD", case.text))
    return len(unicodedata.normalize(form, case.text))


def _bound_of(case: Case, constraint: str) -> object:
    """The bound a constraint names, as the case's options give it, or by default."""
    if constraint == "MAX_LENGTH":
        return case.options.get("max_length", 256)
    return case.options.get("min_length")


def _answer(call: Callable[[], Any], expected: tuple[Any, ...] | None = None) -> tuple[object, ...]:
    try:
        answer = call()
    except IdentifierSyntaxError as error:
        return ("refused", error.rule, error.index)
    except IdentifierConstraintError as error:
        return _broken(error)
    except IdentifierLimitError as error:
        return ("limit", error.limit, error.bound, error.index)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if isinstance(answer, bool):
        return ("valid",) if answer else ("invalid",)
    if answer is None:
        return ("none",)
    if isinstance(answer, IdentifierSyntaxError):
        return ("refused", answer.rule, answer.index)
    if isinstance(answer, IdentifierConstraintError):
        return _broken(answer)
    if isinstance(answer, IdentifierLimitError):
        return ("limit", answer.limit, answer.bound, answer.index)
    if type(answer) is not str:
        return ("raised", f"{type(answer).__name__} is no str")
    return ("read", answer)


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index, stated):
            assert index is not None
            if reason in LIMITS:
                # A limit holds no value: its index is into the text, from its start.
                assert stated is None, f"{case.id} states a value of a limit"
                return ("limit", reason, LIMITS[reason], index + start)
            # An index is into the text that was passed, whatever the form made of it.
            assert stated is None, f"{case.id} states a value of a refusal"
            return ("refused", reason, index + start)
        case Broken(constraint):
            name = constraint.upper()
            return ("broken", name, count_of(case), _bound_of(case, name))
        case Accepted(value):
            return ("read", value)
    raise AssertionError(f"{case.id} states no answer to a read")


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, NoFormat):
        try:
            _format(case.options)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a format"]
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    # The format of the case's options, and the constant where it has none.
    formats = [_format(case.options)]
    if not case.options:
        formats.append(IdentifierFormat.STANDARD)
    failures: list[str] = []
    for fmt in formats:
        for before, after in (("", ""), (_BEFORE, _AFTER)):
            start = len(before)
            failures += _ask(
                fmt, before + text + after, start, start + len(text), _expected(case, start)
            )
        failures += _write(fmt, text, _expected(case, 0))
    return failures


def _ask(
    fmt: IdentifierFormat, larger: str, start: int, end: int, wanted: tuple[object, ...]
) -> list[str]:
    """What each read answers of the range, set against what the case states."""
    failures: list[str] = []
    read = wanted[0] == "read"
    got = _answer(lambda: fmt.read(larger, start, end))
    if got != wanted:
        failures.append(f"read: {got}, and not {wanted}")
    tried = _answer(lambda: fmt.try_read(larger, start, end))
    should = wanted if read else ("none",)
    if tried != should:
        failures.append(f"try_read: {tried}, and not {should}")
    valid = _answer(lambda: fmt.is_valid(larger, start, end))
    if valid != (("valid",) if read else ("invalid",)):
        failures.append(f"is_valid: {valid}")
    writable = _answer(lambda: fmt.is_writable(larger, start, end))
    if writable != (("valid",) if read else ("invalid",)):
        failures.append(f"is_writable: of the range, {writable}")
    # The text as given, where the read reads it, and the same refusal where it does not.
    given = ("read", larger[start:end]) if read else wanted
    text = _answer(lambda: fmt.read_str(larger, start, end))
    if text != given:
        failures.append(f"read_str: {text}, and not {given}")
    tried = _answer(lambda: fmt.try_read_str(larger, start, end))
    if tried != (given if read else ("none",)):
        failures.append(f"try_read_str: {tried}, and not {given}")

    # The value function is handed the very text, the range and the identifier.
    def value(handed: str, pos: int, endpos: int, identifier: str) -> str:
        if handed is not larger or (pos, endpos) != (start, end):
            return "the value function was handed another text or range"
        return identifier

    made = _answer(lambda: fmt.read_value(larger, value, start, end))
    if made != wanted:
        failures.append(f"read_value: {made}, and not {wanted}")
    tried = _answer(lambda: fmt.try_read_value(larger, value, start, end))
    if tried != should:
        failures.append(f"try_read_value: {tried}, and not {should}")
    return failures


def _write(fmt: IdentifierFormat, text: str, wanted: tuple[object, ...]) -> list[str]:
    """The write of the case's text: as given where the read reads it, refused as it refuses."""
    failures: list[str] = []
    read = wanted[0] == "read"
    written = _answer(lambda: fmt.write(text))
    if written != (("read", text) if read else wanted):
        failures.append(f"write: {written}, and not {wanted if not read else text!a}")
    writable = _answer(lambda: fmt.is_writable(text))
    if writable != (("valid",) if read else ("invalid",)):
        failures.append(f"is_writable: {writable}")
    if read and written == ("read", text):
        # What is written reads back to the same identifier.
        again = _answer(lambda: fmt.read(fmt.write(text)))
        if again != wanted:
            failures.append(f"write: read again {again}, and not {wanted}")
    return failures


# The suite, run once.


@dataclass
class Report:
    """What ``run_suite`` asked of a suite, and what it found."""

    files: int = 0
    cases: int = 0
    run: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    # The failures of each case that failed, by its id, and the faults of the suite.
    failed: dict[str, list[str]] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)
    by_file: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return self.run - len(self.failed)


def run_suite(suite: Mapping[str, Family], declared: frozenset[str] = DECLARED) -> Report:
    """Asks every case of the suite that is not skipped, and reports. It raises nothing."""
    report = Report()
    for name, family in suite.items():
        report.faults += [f"{name or 'suite'}: {fault}" for fault in family.faults]
        if name:
            report.files += 1
            report.by_file[name] = len(family.cases)
        for case in family.cases:
            report.cases += 1
            marks = marks_of(case) & declared
            if marks:
                report.skipped.update(marks)
                continue
            report.run += 1
            failures = _judge_case(case)
            if failures:
                report.failed[case.id] = failures
    return report


def _judge_case(case: Case) -> list[str]:
    try:
        return judge(case)
    except Exception as error:  # a case that raises fails, and the others are asked
        return [f"raised {error!r}"]


def load_suite(root: Path) -> dict[str, Family]:
    """The suite of the checkout at ``root``: fetched, and fetched at the commit it pins."""
    other = os.environ.get(HUB)
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = root / ".references" / "PIN"
    pin = _pin(root)
    if not fetched.is_file() or fetched.read_text(encoding="ascii").strip() != pin:
        missing = "the suite is not fetched at HUB_PIN: run scripts/fetch-references.sh"
        return {"": Family(faults=[missing])}
    return read_suite(root / ".references" / "conformance" / "cases", FORMATS)


def _pin(root: Path) -> str:
    found = re.findall(
        r'^HUB_PIN="([0-9a-f]{40})"$',
        (root / "scripts" / "fetch-references.sh").read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert len(found) == 1, "scripts/fetch-references.sh holds no one HUB_PIN"
    return str(found[0])


@cache
def _suite() -> dict[str, Family]:
    return load_suite(ROOT)


def _cases() -> list[Case]:
    return [case for family in _suite().values() for case in family.cases]


@cache
def _report() -> Report:
    return run_suite(_suite())


@pytest.mark.parametrize("file", [*FAMILIES, ""], ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite().get(file)
    assert family is not None, f"{file} is not in the suite"
    prefix = f"{file or 'suite'}: "
    failures = [fault for fault in _report().faults if fault.startswith(prefix)]
    for case in family.cases:
        if case.id in _report().failed:
            failures += [f"{case.id}: {failure}" for failure in _report().failed[case.id]]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures[:50]), pytrace=False)


def test_asks_every_case_there_is() -> None:
    report = _report()
    assert report.faults == []
    assert report.failed == {}
    assert report.by_file == FAMILIES
    assert report.files == len(FAMILIES) == 16
    assert report.cases == TOTAL == sum(FAMILIES.values())
    cases = _cases()
    assert Counter(case.format for case in cases) == FORMS_OF_THE_SUITE
    marked = Counter(mark for case in cases for mark in marks_of(case))
    assert marked == CAPABILITIES
    assert marked.keys() >= DECLARED
    # The cases that mark a capability the port lacks are skipped, and no others.
    assert report.skipped == Counter(SKIPPED)
    skipped = sum(1 for case in cases if marks_of(case) & DECLARED)
    assert skipped == sum(SKIPPED.values()) - (
        sum(1 for case in cases if marks_of(case) >= {"octets", "joiners"}) if HOST_IS_15_0 else 0
    )
    assert report.run == TOTAL - skipped
    assert report.passed == report.run
    assert all(marks_of(case) & DECLARED for case in cases if "octets" in case.capabilities)
    # The six cases of a length below 0 are run, and each is refused, as cases and not skips.
    below = [
        case
        for case in cases
        if any(
            type(case.options.get(name)) is int and case.options[name] < 0
            for name in LENGTH_OPTIONS
        )
    ]
    assert len(below) == BELOW_ZERO
    assert all(isinstance(case.outcome, NoFormat) for case in below)
    assert all(not marks_of(case) & DECLARED for case in below)
    # The 55 cases of a lone surrogate are run, but one that holds a joiner on a host of 15.0.
    run = [case for case in cases if not marks_of(case) & DECLARED]
    assert sum("lone_surrogates" in case.capabilities for case in run) == (
        54 if HOST_IS_15_0 else 55
    )


def _hub_limits() -> list[tuple[str, str, int]]:
    """The rows of the table that the hub's README lists its limits in, under ``## The limits``."""
    other = os.environ.get(HUB)
    base = Path(other) / "conformance" if other else ROOT / ".references" / "conformance"
    lines = (base / "cases" / "README.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("## The limits")
    rows: list[tuple[str, str, int]] = []
    header = False
    for line in lines[start + 1 :]:
        if line.startswith("## "):
            break
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 4:
            continue
        if cells[0] == "Refusal":
            header = True
        elif header and not set(cells[0]) <= {"-"}:
            rows.append((cells[0].strip("`"), cells[1].strip("`"), int(cells[3].replace(",", ""))))
    return rows


def test_the_hub_lists_exactly_the_two_limits_and_this_port_has_their_kind() -> None:
    # A limit that the hub adds, or one it takes away, is a change of this port's: the reader fails
    # and says so, and does not pass a suite that holds a refusal it does not know.
    assert _hub_limits() == [
        ("INPUT_LENGTH", "identifier", 8192),
        ("MARKS_IN_A_ROW", "identifier", 30),
    ]
    assert LIMITS == {"INPUT_LENGTH": 8192, "MARKS_IN_A_ROW": 30}
    refused = {
        case.outcome.reason
        for case in _cases()
        if isinstance(case.outcome, Refused) and case.outcome.reason in LIMITS
    }
    assert refused == set(LIMITS)


def _of(limit: str) -> list[Case]:
    return [c for c in _cases() if isinstance(c.outcome, Refused) and c.outcome.reason == limit]


def _held_to_the_limit(limit: str, cases: list[Case], figure: int) -> None:
    """Each case of a text is refused as the limit, with its figure and the index it states."""
    for case in cases:
        assert isinstance(case.outcome, Refused) and case.outcome.value is None
        assert case.text is not None
        fmt = _format(case.options)
        refusal = refusal_of(fmt, case.text)
        assert isinstance(refusal, IdentifierLimitError), case.id
        assert (refusal.limit, refusal.bound, refusal.index) == (
            limit,
            figure,
            case.outcome.index,
        ), case.id
        with pytest.raises(IdentifierLimitError):
            fmt.read(case.text)
        with pytest.raises(IdentifierLimitError):
            fmt.write(case.text)


def test_each_case_of_the_input_ceiling_is_refused_as_the_limit_with_its_figure_and_index() -> None:
    cases = _of("INPUT_LENGTH")
    assert len(cases) == 32
    # The 7 of octets are skipped, since the port reads no octets, and the 25 of a text are run.
    run = [case for case in cases if not marks_of(case) & DECLARED]
    assert len(run) == 25
    for case in run:
        assert isinstance(case.outcome, Refused) and case.outcome.index == 8192, case.id
        assert len(case.text or "") > 8192, case.id
    _held_to_the_limit("INPUT_LENGTH", run, 8192)


def test_each_case_of_marks_in_a_row_is_refused_as_the_limit_with_its_figure_and_index() -> None:
    cases = _of("MARKS_IN_A_ROW")
    # None is of octets. Two hold U+200C or U+200D, which a host of Unicode 15.0 reads otherwise,
    # and are skipped there.
    assert len(cases) == 117
    run = [case for case in cases if not marks_of(case) & DECLARED]
    assert len(run) == (115 if HOST_IS_15_0 else 117)
    _held_to_the_limit("MARKS_IN_A_ROW", run, 30)


def test_no_test_skips_and_one_that_does_fails(pytester: pytest.Pytester) -> None:
    # A check that the suite was fetched, made a skip, would pass where the suite is not there. The
    # conftest of the tests turns a skip into a failure, and this is seen in a run of its own.
    pytester.makeconftest((Path(__file__).parent / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(
        """
        import pytest

        def test_skips():
            pytest.skip("not fetched")

        @pytest.mark.skip
        def test_is_marked():
            pass

        def test_passes():
            pass
        """
    )
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(passed=1, failed=1, errors=1)
    assert "no test of this library is" in result.stdout.str()
    # And nothing in these tests asks for a skip.
    for path in sorted(Path(__file__).parent.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        asked = {
            node.attr if isinstance(node, ast.Attribute) else node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute | ast.Name)
        }
        assert not asked & {"skip", "skipif", "importorskip", "xfail"}, path.name


def test_the_pin_is_one_commit_and_the_suite_is_that_commit() -> None:
    pin = _pin(ROOT)
    assert re.fullmatch(r"[0-9a-f]{40}", pin)
    script = (ROOT / "scripts" / "fetch-references.sh").read_text(encoding="utf-8")
    assert script.count("HUB_PIN=") == 1
    fetched = ROOT / ".references" / "PIN"
    assert fetched.read_text(encoding="ascii").strip() == pin


def test_a_suite_that_is_not_fetched_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "fetch-references.sh").write_text(
        f'HUB_PIN="{"a" * 40}"\n', encoding="utf-8"
    )
    monkeypatch.delenv(HUB, raising=False)
    missing = run_suite(load_suite(tmp_path))
    assert missing.cases == 0 and len(missing.faults) == 1
    assert "not fetched" in missing.faults[0]
    (tmp_path / ".references").mkdir()
    (tmp_path / ".references" / "PIN").write_text("b" * 40 + "\n", encoding="ascii")
    other = run_suite(load_suite(tmp_path))
    assert other.cases == 0 and "not fetched at HUB_PIN" in other.faults[0]


# Wrong answers planted in the cases that the real suite holds, and asked through ``run_suite``.


def _planted(case: Case) -> Report:
    """The case that is changed, run as the real suite is: by ``run_suite``, and alone."""
    return run_suite({"planted.json": Family(cases=[case])})


def _first_and_last(select: Callable[[Case], bool], *, none: bool = False) -> list[Case]:
    chosen = [case for case in _cases() if not marks_of(case) & DECLARED and select(case)]
    assert chosen or none, "no case is of the kind"
    return [chosen[0], chosen[-1]] if chosen else []


def _fails(case: Case, wrong: Case, *checks: str) -> None:
    """The wrong case alone fails, in each of the checks named, and the true one passes."""
    assert _report().failed.get(case.id) is None
    report = _planted(wrong)
    assert list(report.failed) == [case.id], (case.id, report.failed)
    found = {line.split(" ")[0].rstrip(":") for line in report.failed[case.id]}
    assert set(checks) <= found, (case.id, checks, report.failed[case.id])


def _refused_for(reason: str) -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Refused) and case.outcome.reason == reason


def test_finds_a_wrong_reason_and_a_wrong_index_of_each_reason() -> None:
    reasons = list(_REASONS)
    for reason in reasons:
        # On a host of 15.0 every case of a joiner is skipped, and none of them is planted.
        none = HOST_IS_15_0 and reason == "JOINER_OUT_OF_CONTEXT"
        for case in _first_and_last(_refused_for(reason), none=none):
            assert isinstance(case.outcome, Refused)
            index = case.outcome.index
            assert index is not None
            other = reasons[(reasons.index(reason) + 1) % len(reasons)]
            for wrong in (
                replace(case, outcome=replace(case.outcome, reason=other)),
                replace(case, outcome=replace(case.outcome, index=index + 1)),
                *([replace(case, outcome=replace(case.outcome, index=index - 1))] if index else []),
            ):
                _fails(case, wrong, "read", "read_str")


def test_finds_a_refusal_that_is_a_read_and_a_read_that_is_a_refusal() -> None:
    for case in _first_and_last(lambda case: isinstance(case.outcome, Refused)):
        _fails(
            case,
            replace(case, outcome=Accepted("x", None)),
            "read",
            "try_read",
            "is_valid",
        )
    for case in _first_and_last(lambda case: isinstance(case.outcome, Accepted)):
        wrong = replace(case, outcome=Refused("EMPTY", 0))
        _fails(case, wrong, "read", "try_read", "is_valid", "read_str")


def test_finds_a_wrong_value_read() -> None:
    for case in _first_and_last(lambda case: isinstance(case.outcome, Accepted)):
        assert isinstance(case.outcome, Accepted)
        value = case.outcome.value
        for changed in (value + "a", value[:-1], "a" + value):
            _fails(
                case,
                replace(case, outcome=Accepted(changed, None)),
                "read",
                "try_read",
            )


def test_finds_a_wrong_constraint_and_a_wrong_length() -> None:
    for case in _first_and_last(lambda case: isinstance(case.outcome, Broken)):
        assert isinstance(case.outcome, Broken)
        other = "min_length" if case.outcome.constraint == "max_length" else "max_length"
        _fails(case, replace(case, outcome=Broken(other)), "read", "read_str")
        _fails(case, replace(case, outcome=Accepted("a", None)), "read", "is_valid")


def test_finds_a_count_one_more_or_one_less_of_a_read_and_of_a_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The library's refusal is made to answer a count off by one, of a read or of a write, and the
    # runner fails the case in exactly the entry points that raise it.
    def read_length(change: int) -> Callable[..., Exception]:
        def length(self: object, *handed: Any) -> Exception:
            constraint, count, bound = handed[-3:]
            return IdentifierConstraintError(constraint, bound, count + change)

        return length

    cases = _first_and_last(lambda case: isinstance(case.outcome, Broken))
    constraints = set()
    for case in [*cases, *_first_and_last(_broken_by("min_length"))]:
        assert isinstance(case.outcome, Broken) and _report().failed.get(case.id) is None
        constraints.add(case.outcome.constraint)
        for change in (1, -1):
            for refusal, checks in (
                ("_LibraryReadRefusal", {"read", "read_str", "read_value"}),
                ("_LibraryWriteRefusal", {"write"}),
            ):
                with monkeypatch.context() as patch:
                    patch.setattr(getattr(format_module, refusal), "length", read_length(change))
                    report = _planted(case)
                assert list(report.failed) == [case.id], (case.id, change, refusal)
                found = {line.split(" ")[0].rstrip(":") for line in report.failed[case.id]}
                assert found == checks, (case.id, change, refusal, report.failed[case.id])
    assert constraints == {"max_length", "min_length"}


def _broken_by(constraint: str) -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Broken) and case.outcome.constraint == constraint


def _limits() -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Refused) and case.outcome.reason in LIMITS


def test_finds_a_wrong_limit_a_wrong_figure_and_a_wrong_index_of_it() -> None:
    cases = _first_and_last(_limits())
    assert len(cases) == 2
    for case in cases:
        assert isinstance(case.outcome, Refused) and case.outcome.index is not None
        index = case.outcome.index
        for wrong in (
            replace(case, outcome=replace(case.outcome, reason="NOT_START_CHARACTER")),
            replace(case, outcome=replace(case.outcome, reason="EMPTY")),
            replace(case, outcome=replace(case.outcome, index=index + 1)),
            replace(case, outcome=replace(case.outcome, index=index - 1)),
            replace(case, outcome=Broken("max_length")),
            replace(case, outcome=Accepted("a", None)),
        ):
            _fails(case, wrong, "read", "read_str")
    # A syntax refusal stated as the limit, and so a constraint, is found.
    for case in _first_and_last(
        lambda c: isinstance(c.outcome, Refused) and c.outcome.reason == "NOT_START_CHARACTER"
    ):
        assert isinstance(case.outcome, Refused)
        _fails(
            case,
            replace(case, outcome=replace(case.outcome, reason="INPUT_LENGTH")),
            "read",
        )
    for case in _first_and_last(lambda c: isinstance(c.outcome, Broken)):
        _fails(
            case,
            replace(case, outcome=Refused("INPUT_LENGTH", 8192)),
            "read",
            "read_str",
        )


def test_finds_a_figure_of_the_limit_that_is_not_the_hubs(monkeypatch: pytest.MonkeyPatch) -> None:
    case = _first_and_last(_limits())[0]
    assert _report().failed.get(case.id) is None
    for figure in (8191, 8193):
        monkeypatch.setitem(LIMITS, "INPUT_LENGTH", figure)
        report = _planted(case)
        assert list(report.failed) == [case.id], figure
        assert any("limit" in line for line in report.failed[case.id])


def test_finds_options_that_make_a_format_where_none_is_to_be_and_none_where_one_is() -> None:
    for case in _first_and_last(lambda case: isinstance(case.outcome, NoFormat)):
        _fails(case, replace(case, outcome=Accepted("a", None), text="a"), "raised")
    for case in _first_and_last(lambda case: bool(case.options) and case.text is not None):
        bad = {**case.options, "max_length": 0}
        _fails(case, replace(case, options=bad), "raised")


def _planted_suite(kind: str, tmp_path: Path) -> tuple[Path, list[str]]:
    base = (
        Path(os.environ[HUB]) / "conformance"
        if HUB in os.environ
        else ROOT / ".references" / "conformance"
    )
    out = tmp_path / "cases"
    done = subprocess.run(
        [
            sys.executable,
            "-I",
            str(base / "tools" / "ltr8cases.py"),
            "plant",
            "--kind",
            kind,
            "--cases",
            str(base / "cases"),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return out, done.stdout.splitlines()


def test_the_hubs_tool_plants_wrong_answers_and_each_is_found(tmp_path: Path) -> None:
    out, changed = _planted_suite("answer", tmp_path)
    assert len(changed) >= 3
    report = run_suite(read_suite(out, FORMATS))
    # A plant that no case of the contract can hold is a fault of the reader, and the rest fail.
    refused_by_reader = {i for i in changed for fault in report.faults if f"case {i}:" in fault}
    assert set(report.failed) | refused_by_reader == set(changed), (changed, report.failed)
    assert set(report.failed).isdisjoint(refused_by_reader)


def test_the_hubs_tool_plants_faults_of_layout_and_the_reader_finds_those_it_reads(
    tmp_path: Path,
) -> None:
    # Keys out of order and a second space are the hub's check.py's to find: this reader takes the
    # values, and not the layout. It finds a repeated id and a byte beyond ASCII.
    out, notes = _planted_suite("layout", tmp_path)
    assert len(notes) == 4
    report = run_suite(read_suite(out, FORMATS))
    found = {fault.split(":")[0] for fault in report.faults}
    assert {"suite", "choice-octets.json"} <= found, (notes, report.faults)
