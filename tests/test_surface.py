"""The public surface: the names a caller imports, and what each says of itself."""

import copy
import inspect
import pickle
import typing
from pathlib import Path

import pytest

import ltr8.unicode_identifier as library

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "ltr8" / "unicode_identifier"

SURFACE = {
    "Base",
    "Collision",
    "ConfusableScope",
    "Constraint",
    "IdentifierConstraintError",
    "IdentifierFormat",
    "IdentifierLimitError",
    "IdentifierParserError",
    "IdentifierProfile",
    "IdentifierSyntaxError",
    "IdentifierValue",
    "IncoherentProfileError",
    "JoiningType",
    "Limit",
    "Normalization",
    "RESTRICTION_LEVELS",
    "RestrictionLevel",
    "Rule",
    "UNICODE_VERSIONS",
    "Unicode",
    "UnicodeVersion",
    "Violation",
    "ZWJ",
    "ZWNJ",
    "is_default_ignorable",
    "is_id_continue",
    "is_id_start",
    "is_normalized",
    "is_pattern_whitespace",
    "is_virama",
    "is_whitespace",
    "is_xid_continue",
    "is_xid_start",
    "joiner_permitted",
    "joining_type",
    "normalize",
    "restricts_characters",
    "restricts_scripts",
    "script_named",
    "script_of",
}


def test_the_surface_is_exactly_these_names() -> None:
    assert set(library.__all__) == SURFACE
    assert len(library.__all__) == len(SURFACE)
    public = {name for name in dir(library) if not name.startswith("_")}
    assert public == SURFACE


def test_the_package_is_a_namespace_of_the_family_and_typed() -> None:
    assert not (ROOT / "src" / "ltr8" / "__init__.py").exists()
    assert (SRC / "py.typed").is_file()
    assert library.__name__ == "ltr8.unicode_identifier"


@pytest.mark.parametrize("name", sorted(SURFACE))
def test_a_name_is_shown_by_the_name_a_caller_imports_it_by(name: str) -> None:
    member = getattr(library, name)
    if inspect.isclass(member) or inspect.isfunction(member):
        assert member.__module__ == "ltr8.unicode_identifier", name


def _public_classes() -> list[type]:
    """Every class of the surface, and every class nested in one as a public attribute."""
    found: list[type] = []
    waiting = [getattr(library, name) for name in sorted(SURFACE)]
    while waiting:
        member = waiting.pop()
        if not inspect.isclass(member) or member in found:
            continue
        found.append(member)
        waiting += [
            value
            for attribute, value in vars(member).items()
            if not attribute.startswith("_") and inspect.isclass(value)
        ]
    return found


def test_every_public_class_names_the_package_and_is_found_by_its_name() -> None:
    classes = _public_classes()
    nested = [cls for cls in classes if "." in cls.__qualname__]
    assert {cls.__qualname__ for cls in nested} >= {
        "IdentifierFormat.ReadRefusal",
        "IdentifierFormat.WriteRefusal",
    }
    for cls in classes:
        assert cls.__module__ == "ltr8.unicode_identifier", cls.__qualname__
        # The pair finds the class, so that a pickle by reference and a copy give it back.
        found: object = library
        for part in cls.__qualname__.split("."):
            found = getattr(found, part)
        assert found is cls, cls.__qualname__
        assert pickle.loads(pickle.dumps(cls)) is cls
        assert copy.copy(cls) is cls and copy.deepcopy(cls) is cls
    signature = str(inspect.signature(library.IdentifierFormat))
    assert "_format" not in signature
    assert "read_refusal: ltr8.unicode_identifier.IdentifierFormat.ReadRefusal | None" in signature
    for protocol in (library.IdentifierFormat.ReadRefusal, library.IdentifierFormat.WriteRefusal):
        typing.get_type_hints(protocol)
        for method in ("syntax", "length", "limit"):
            assert "return" in typing.get_type_hints(getattr(protocol, method))


def _callables() -> list[tuple[str, object]]:
    found: list[tuple[str, object]] = []
    for name in sorted(SURFACE):
        member = getattr(library, name)
        if inspect.isfunction(member):
            found.append((name, member))
        elif inspect.isclass(member):
            for attribute, raw in vars(member).items():
                if attribute.startswith("_") and attribute not in ("__init__", "__new__"):
                    continue
                value = raw
                if isinstance(raw, classmethod | staticmethod):
                    value = raw.__func__
                elif isinstance(raw, property):
                    value = raw.fget
                if inspect.isfunction(value):
                    found.append((f"{name}.{attribute}", value))
    return found


def test_every_hint_of_the_surface_resolves() -> None:
    callables = _callables()
    assert len(callables) > 60
    for name, function in callables:
        hints = typing.get_type_hints(function)  # a hint that names nothing raises NameError
        if name.endswith(("__init__", "__new__")):
            continue
        assert "return" in hints, name


def test_every_function_and_class_of_the_surface_says_what_it_is() -> None:
    for name in sorted(SURFACE):
        member = getattr(library, name)
        if inspect.isclass(member) or inspect.isfunction(member):
            assert (member.__doc__ or "").strip(), name
    for name, function in _callables():
        if name.endswith(("__init__", "__new__")):
            continue
        assert (getattr(function, "__doc__", None) or "").strip(), name


def test_no_module_postpones_its_annotations() -> None:
    # A hint is read at run time by get_type_hints, and a ``from __future__ import annotations``
    # would make each a string that a caller's tools resolve with the wrong globals.
    for path in sorted(SRC.glob("*.py")):
        assert "from __future__ import annotations" not in path.read_text(encoding="utf-8")


def test_a_name_of_a_type_is_a_literal_with_the_names_the_library_takes() -> None:
    assert typing.get_args(library.UnicodeVersion) == library.UNICODE_VERSIONS
    assert library.UNICODE_VERSIONS == ("15.0", "15.1", "16.0", "17.0", "18.0")
    assert typing.get_args(library.Normalization) == (
        "NONE",
        "NFC",
        "NFD",
        "NFKC",
        "NFKD",
        "NFKC_CASEFOLD",
        "ASCII_CASEFOLD",
    )
    assert library.RESTRICTION_LEVELS == (
        "ASCII_ONLY",
        "SINGLE_SCRIPT",
        "HIGHLY_RESTRICTIVE",
        "MODERATELY_RESTRICTIVE",
        "MINIMALLY_RESTRICTIVE",
        "UNRESTRICTED",
    )
    assert (library.ZWNJ, library.ZWJ) == ("\u200c", "\u200d")
    assert typing.get_args(library.Constraint) == ("MIN_LENGTH", "MAX_LENGTH")
    assert typing.get_args(library.Limit) == ("INPUT_LENGTH", "MARKS_IN_A_ROW")


def test_the_licences_are_the_same_bytes_in_the_package_and_beside_it() -> None:
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("                                 Apache License")
    assert licence.rstrip().endswith("limitations under the License.")
    assert "Copyright 2026 Litterat Pty Ltd" in licence
    assert "Unicode" in (ROOT / "LICENSE-unicode.txt").read_text(encoding="utf-8")


def test_a_line_of_the_repository_is_at_most_100_columns_and_ascii_in_tests() -> None:
    for folder in ("src", "tests", "scripts"):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.suffix not in (".py", ".sh") or "_data_" in path.name or path.name == "_ucd.py":
                continue
            # The shared reader, tests/hub/, is the same bytes in every Python port, held so by its
            # own tests, and is no file of this port's to keep to this port's rules.
            if path.parent == ROOT / "tests" / "hub":
                continue
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), 1):
                assert len(line) <= 100, f"{path.name}:{number}"
            if folder == "tests":
                assert text.isascii(), f"{path.name} holds a character that is no ASCII"
                assert not any(ord(c) < 32 and c not in "\n" for c in text), path.name


def test_the_prose_is_wrapped_at_100_columns_but_for_tables_and_links() -> None:
    for name in ("README.md", "CLAUDE.md", "CHANGELOG.md", "CONTRIBUTING.md", "NOTICE"):
        for number, line in enumerate((ROOT / name).read_text(encoding="utf-8").splitlines(), 1):
            assert len(line) <= 100 or line.startswith("|") or "http" in line, f"{name}:{number}"
            assert line.isascii() or name == "CLAUDE.md", f"{name}:{number}"
