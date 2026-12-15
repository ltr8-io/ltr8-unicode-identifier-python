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
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    IdentifierConstraintError,
    IdentifierParser,
    IdentifierProfile,
    IdentifierSyntaxError,
    normalize,
)
from tests import LONE
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoParser,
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
    "choice-lengths.json": 90,
    "choice-octets.json": 257,
    "choice-surrogates.json": 39,
    "first-fault.json": 27,
    "forms.json": 238,
    "joiners.json": 107,
    "long-runs.json": 88,
    "no-joiners.json": 11,
    "options.json": 108,
    "profiles.json": 160,
    "properties.json": 466,
    "sampled.json": 60,
    "shapes.json": 85,
    "values.json": 74,
}
TOTAL = 1_810
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"joiners": 107, "lone_surrogates": 39, "octets": 257}
# The port reads a ``str``, so it lacks ``octets``. On a host of Unicode 15.0, where U+200C and
# U+200D are no ``XID_Continue``, it lacks ``joiners`` as well.
DECLARED: frozenset[str] = frozenset({"octets", "joiners"} if HOST_IS_15_0 else {"octets"})
SKIPPED = {"octets": 257} | ({"joiners": 107} if HOST_IS_15_0 else {})
# The cases that state a length below 0, which an unsigned integer could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = 6
FORMS_OF_THE_SUITE = {"identifier": 1_810}

# What the hub's README says of the format.

_LARGEST = 2**53 - 1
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
    reasons=_REASONS,
    constraints=frozenset(LENGTH_OPTIONS),
    defaults=frozenset({"max_length"}),
    reads=True,
    writes=False,
    carries_value=True,
)
FORMATS = {"identifier": FORMAT}

# What the library answers, as the suite states it.


def _parser(options: Mapping[str, Any]) -> IdentifierParser:
    """The parser that the options are, as the library takes them: a text is a ``str``."""
    given: dict[str, Any] = {
        name: text_value(value) if name in TEXT_OPTIONS else value
        for name, value in options.items()
        if name not in LENGTH_OPTIONS
    }
    lengths = {name: options[name] for name in LENGTH_OPTIONS if name in options}
    return IdentifierParser(IdentifierProfile(**given), **lengths)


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


def _answer(call: Callable[[], Any], expected: tuple[Any, ...] | None = None) -> tuple[object, ...]:
    try:
        answer = call()
    except IdentifierSyntaxError as error:
        return ("refused", error.rule, error.index, error.in_value)
    except IdentifierConstraintError as error:
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if isinstance(answer, bool):
        return ("valid",) if answer else ("invalid",)
    if answer is None:
        return ("none",)
    if isinstance(answer, IdentifierSyntaxError):
        return ("refused", answer.rule, answer.index, answer.in_value)
    if isinstance(answer, IdentifierConstraintError):
        return ("broken", answer.constraint)
    if type(answer) is not str:
        return ("raised", f"{type(answer).__name__} is no str")
    return ("read", answer)


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index, stated):
            assert index is not None
            # An index is into the value where there is one, and into the text otherwise.
            return (
                ("refused", reason, index, True)
                if stated is not None
                else ("refused", reason, index + start, False)
            )
        case Broken(constraint):
            return ("broken", constraint.upper())
        case Accepted(value):
            return ("read", value)
    raise AssertionError(f"{case.id} states no answer to a read")


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, NoParser):
        try:
            _parser(case.options)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a parser"]
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    parser = _parser(case.options)
    failures: list[str] = []
    for before, after in (("", ""), (_BEFORE, _AFTER)):
        start = len(before)
        failures += _ask(
            parser, before + text + after, start, start + len(text), _expected(case, start)
        )
    failures += _judge_value(case, parser)
    return failures


def _ask(
    parser: IdentifierParser, larger: str, start: int, end: int, wanted: tuple[object, ...]
) -> list[str]:
    """What each entry point answers of the range, set against what the case states."""
    failures: list[str] = []
    got = _answer(lambda: parser.parse(larger, start, end))
    if got != wanted:
        failures.append(f"parse: {got}, and not {wanted}")
    tried = _answer(lambda: parser.try_parse(larger, start, end))
    should = wanted if wanted[0] == "read" else ("none",)
    if tried != should:
        failures.append(f"try_parse: {tried}, and not {should}")
    valid = _answer(lambda: parser.is_valid(larger, start, end))
    if valid != (("valid",) if wanted[0] == "read" else ("invalid",)):
        failures.append(f"is_valid: {valid}")
    refusal = _answer(lambda: parser.refusal(larger, start, end))
    if wanted[0] == "read":
        if refusal != ("none",):
            failures.append(f"refusal: {refusal}, and not none")
    elif refusal != wanted:
        failures.append(f"refusal: {refusal}, and not {wanted}")
    return failures


def _judge_value(case: Case, parser: IdentifierParser) -> list[str]:
    """The value of a refusal is what the form makes of the text, exactly where it is another."""
    outcome = case.outcome
    assert case.text is not None
    if not isinstance(outcome, Refused):
        return []
    form = parser.profile.normalization
    made = normalize(form, case.text)
    if outcome.value is not None:
        return [] if made == outcome.value else [f"value: {made!a}, and not {outcome.value!a}"]
    lone = any(0xD800 <= ord(c) < 0xE000 for c in case.text)
    if lone or made == case.text:
        return []
    return [f"value: the form changes the text to {made!a}, and the case states no value"]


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
    assert report.files == len(FAMILIES) == 14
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
    assert all(isinstance(case.outcome, NoParser) for case in below)
    assert all(not marks_of(case) & DECLARED for case in below)
    # The 39 cases of a lone surrogate are run.
    run = [case for case in cases if not marks_of(case) & DECLARED]
    assert sum("lone_surrogates" in case.capabilities for case in run) == 39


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
