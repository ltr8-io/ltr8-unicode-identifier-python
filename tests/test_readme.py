"""
The README's examples, run as they are written, and the figures it states of the limits, the
suite and the costs. In an example, an expression with a comment after it has the value whose
``ascii`` the comment is.
"""

import ast
import re
import runpy
import sys
from pathlib import Path
from typing import Any

import pytest

import ltr8.unicode_identifier as library
from ltr8.unicode_identifier import IdentifierFormat, IdentifierProfile
from tests.hub_adapter import COUNTS, COUNTS_15_0

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
# The prose as one line, which is wrapped.
PROSE = " ".join(README.split())
_BLOCK = re.compile(r"^( *)```python\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
_STATED = re.compile(r"  # (.*)$")


class _Stated(ast.NodeTransformer):
    """Passes each expression that has a comment to ``check``, with the comment."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.count = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        assert node.end_lineno is not None
        comment = _STATED.search(self._lines[node.end_lineno - 1])
        if comment is None:
            return node
        self.count += 1
        arguments = [node.value, ast.Constant(comment[1])]
        return ast.Expr(ast.Call(ast.Name("check", ast.Load()), arguments, []))


def test_the_examples_answer_as_written() -> None:
    checked: list[str] = []

    def check(value: object, stated: str) -> None:
        assert ascii(value) == stated
        checked.append(stated)

    # One after another, as a reader meets them, so a later one uses the names of an earlier.
    names: dict[str, Any] = {"check": check}
    blocks = _BLOCK.findall(README)
    assert len(blocks) == README.count("```python") == 11
    stated = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        stated += transformer.count
    assert stated == 43
    # Each was run: an expression in an ``except`` that was never entered checks nothing.
    assert len(checked) == stated


def test_names_every_public_name() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name


def test_states_the_limits_and_the_conformance_counts() -> None:
    assert "| An identifier | 256 | 2,048 |" in PROSE
    assert IdentifierFormat(profile=IdentifierProfile()).max_length == 256
    assert IdentifierFormat(profile=IdentifierProfile(), max_length=2048).max_length == 2048
    with pytest.raises(ValueError, match="above 2048"):
        IdentifierFormat(profile=IdentifierProfile(), max_length=2049)
    total = COUNTS.run + sum(COUNTS.skipped.values())
    assert total == COUNTS_15_0.run + sum(COUNTS_15_0.skipped.values())
    assert f"{total:,} cases of 17 files, written to version 3 of the case format" in PROSE
    skipped = sum(COUNTS_15_0.skipped.values())
    assert f"suite runs {COUNTS_15_0.run:,} and skips {skipped}" in PROSE
    assert f"the {COUNTS_15_0.skipped['octets']} cases of `octets`" in PROSE
    assert f"the {COUNTS_15_0.skipped['joiners']} of `joiners`" in PROSE
    assert f"it runs {COUNTS.run:,} and skips the {COUNTS.skipped['octets']}" in PROSE
    assert "The 25 cases of the input ceiling that are of a text are run" in PROSE
    assert (
        "and so are the 198 of marks in a row, but the 2 of them that hold a joiner on 3.12"
        in PROSE
    )
    assert "the 7 of octets are skipped" in PROSE
    assert "the 68 that state a count among them, and each of the 44 values" in PROSE
    assert COUNTS.asked["read again"] == 68
    assert COUNTS.asked["read again"] - COUNTS.asked["read again, nothing read"] == 44


def test_states_the_input_ceiling_and_the_cost_of_the_worst_text_at_it() -> None:
    assert "A text over 8,192 code points is a limit" in PROSE
    assert "the input ceiling of 8,192 code points," in PROSE
    assert "More than 30 marks in a row is a limit" in PROSE
    assert "The dearest text at the input ceiling is U+FDFA under `NFKC`, on every host." in PROSE
    assert "a letter and 8,191 marks in descending runs of their combining classes" in PROSE
    assert "A format has no such allowance." in PROSE
    assert "`normalize` and `skeleton` may grow to 128 from 256 to 2,048" in PROSE
    assert "python scripts/measure.py --ceiling" in README
    # The costs it states are each a row of its table, for the two Pythons that CI runs.
    for row in ("| U+1F82, then 30 of U+0344, repeated | 3.12.0 |", "| | 3.15.3 |"):
        assert row in README


def test_states_the_unicode_version_of_each_python() -> None:
    table = {"3.12": "15.0", "3.13": "15.1", "3.14": "16.0", "3.15": "17.0"}
    for python, unicode in table.items():
        assert f"| {python} | {unicode} |" in PROSE
    assert sys.version_info >= (3, 12)
    assert "Python 3.12 or later" in PROSE


def test_states_each_ceiling_of_the_costs_it_names() -> None:
    measure = runpy.run_path(str(ROOT / "scripts" / "measure.py"))
    ceilings = measure["CEILINGS"]
    stated = re.findall(r"^\| ([^|]+) \| ([\d.]+) \| ([\d.]+) \|$", README, re.MULTILINE)
    rows = {name.strip(): (float(time), float(memory)) for name, time, memory in stated}
    assert {k: v for k, v in rows.items() if k in ceilings} == ceilings
    assert len(ceilings) == 16
    shapes = len(measure["_shapes"]())
    assert f"tries {shapes} shapes of text at 256 and at 2,048 for each of 16" in PROSE
    assert "The four formats are given 256, 2,048 and 8,192 code points" in PROSE
    assert measure["CEILING"] == 8192
    assert "**On CPython 3.12.0, 3.13.0 and 3.14.0 the host's `unicodedata.normalize` is" in PROSE
    assert "normalize NFC" in measure["NORMALIZING"] and "skeleton" in measure["NORMALIZING"]
    # A format refuses a long run of marks before any form, so it has no allowance for a host.
    assert not any(name.startswith("is_valid") for name in measure["NORMALIZING"])
    assert set(measure["NORMALIZING"]) <= set(ceilings)


def test_states_what_a_refusal_holds_and_what_an_index_costs() -> None:
    assert "A refusal holds a rule and an index into the text that the caller passed" in PROSE
    assert "`in_value`" not in README
    assert "puts 14 in it" in PROSE
