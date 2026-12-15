"""
What the library answers of each code point, set against the hub's data files, which are read here
by code of their own. The properties of a character are the host's and the tables are of 18.0 and
earlier, so each test says which version of the host it holds for.
"""

import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import get_args

import pytest

from ltr8.unicode_identifier import (
    UNICODE_VERSIONS,
    Normalization,
    Unicode,
    UnicodeVersion,
    is_default_ignorable,
    is_id_continue,
    is_id_start,
    is_normalized,
    is_pattern_whitespace,
    is_virama,
    is_whitespace,
    is_xid_continue,
    is_xid_start,
    joiner_permitted,
    joining_type,
    normalize,
    script_of,
)
from ltr8.unicode_identifier._properties import vowel_dependent
from ltr8.unicode_identifier._unicode import _tables
from tests import ucd

ROOT = Path(__file__).resolve().parent.parent
SCALARS = [c for c in range(0x110000) if not 0xD800 <= c < 0xE000]
HOST = unicodedata.unidata_version[:-2]


def test_the_tables_are_current() -> None:
    """The tables are what the generator makes of ``.references/ucd``, and nothing by hand."""
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_tables.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("version", UNICODE_VERSIONS)
def test_identifier_status_is_the_file_of_the_version(version: UnicodeVersion) -> None:
    allowed = ucd.code_points(version, "IdentifierStatus.txt", "Allowed")
    unicode = Unicode.of(version)
    assert {c for c in SCALARS if unicode.is_identifier_allowed(chr(c))} == allowed


@pytest.mark.parametrize("version", UNICODE_VERSIONS)
def test_a_skeleton_is_what_the_confusables_file_maps(version: UnicodeVersion) -> None:
    unicode = Unicode.of(version)
    checked = 0
    for first, last, fields in ucd.lines(version, "confusables.txt"):
        assert first == last
        target = "".join(chr(int(word, 16)) for word in fields[0].split())
        if unicodedata.normalize("NFD", chr(first)) == chr(first):
            # UTS #39: the text in NFD, each character mapped, the whole in NFD. From 15.1 a
            # default ignorable is removed first, and so maps to nothing.
            ignorable = version != "15.0" and is_default_ignorable(chr(first))
            wanted = "" if ignorable else unicodedata.normalize("NFD", target)
            assert unicode.skeleton(chr(first)) == wanted, hex(first)
            checked += 1
    assert checked > 5000


@pytest.mark.parametrize("version", UNICODE_VERSIONS)
def test_default_ignorables_leave_the_skeleton_from_15_1(version: UnicodeVersion) -> None:
    unicode = Unicode.of(version)
    assert unicode.skeleton("a\u2060b") == ("a\u2060b" if version == "15.0" else "ab")
    assert unicode.skeleton("a\u00adb") == (
        "ab" if version != "15.0" else unicode.skeleton("a\u00adb")
    )


def test_default_ignorable_whitespace_and_pattern_whitespace_are_the_files() -> None:
    di = ucd.code_points("18.0", "DerivedCoreProperties.txt", "Default_Ignorable_Code_Point")
    ws = ucd.code_points("18.0", "PropList.txt", "White_Space")
    pws = ucd.code_points("18.0", "PropList.txt", "Pattern_White_Space")
    assert {c for c in SCALARS if is_default_ignorable(chr(c))} == di
    assert {c for c in SCALARS if is_whitespace(chr(c))} == ws
    assert {c for c in SCALARS if is_pattern_whitespace(chr(c))} == pws


def test_a_surrogate_has_no_property() -> None:
    for c in (0xD800, 0xDBFF, 0xDC00, 0xDFFF):
        ch = chr(c)
        assert not is_xid_start(ch)
        assert not is_xid_continue(ch)
        assert not is_id_start(ch)
        assert not is_id_continue(ch)
        assert not is_default_ignorable(ch)
        assert not is_whitespace(ch)
        assert not is_virama(ch)
        assert joining_type(ch) == "NON_JOINING"
        assert script_of(ch) == "Unknown"


def test_the_xid_properties_are_the_hosts_of_every_code_point() -> None:
    for c in SCALARS:
        ch = chr(c)
        assert is_xid_start(ch) == (ch.isidentifier() and ch != "_")
        assert is_xid_continue(ch) == ("a" + ch).isidentifier()


def test_the_id_properties_hold_the_xid_properties() -> None:
    for c in SCALARS:
        ch = chr(c)
        if is_xid_start(ch):
            assert is_id_start(ch)
        if is_xid_continue(ch):
            assert is_id_continue(ch)
        if is_id_start(ch):
            assert is_id_continue(ch)


def test_the_properties_are_the_derived_file_on_a_host_of_15_0() -> None:
    # The file for the host is held for 15.0 alone, so no other host is asked this.
    if HOST != "15.0":
        assert HOST in {"15.1", "16.0", "17.0"}
        return
    names = {
        "XID_Start": is_xid_start,
        "XID_Continue": is_xid_continue,
        "ID_Start": is_id_start,
        "ID_Continue": is_id_continue,
    }
    for name, answer in names.items():
        expected = ucd.code_points("15.0", "DerivedCoreProperties.txt", name)
        assert {c for c in SCALARS if answer(chr(c))} == expected, name


def test_joining_types_follow_arabic_shaping() -> None:
    listed: dict[int, str] = {}
    names = {"U": "NON_JOINING", "C": "JOIN_CAUSING", "D": "DUAL_JOINING", "L": "LEFT_JOINING"}
    names |= {"R": "RIGHT_JOINING", "T": "TRANSPARENT"}
    for first, last, fields in ucd.lines("18.0", "ArabicShaping.txt"):
        for c in range(first, last + 1):
            listed[c] = names[fields[1]]
    for c in SCALARS:
        ch = chr(c)
        category = unicodedata.category(ch)
        if c in listed and category != "Cn":
            assert joining_type(ch) == listed[c], hex(c)
        elif category in ("Mn", "Me", "Cf"):
            assert joining_type(ch) == "TRANSPARENT", hex(c)
        elif category == "Cn":
            assert joining_type(ch) == "NON_JOINING"
        else:
            assert joining_type(ch) == "NON_JOINING", hex(c)


def test_a_script_is_the_host_assigned_character_in_scripts_txt() -> None:
    spans = [
        (first, last, fields[0].replace(" ", "_"))
        for first, last, fields in ucd.lines("18.0", "Scripts.txt")
    ]
    for first, last, name in spans:
        for c in (first, last):
            if unicodedata.category(chr(c)) != "Cn":
                assert script_of(chr(c)) == name, hex(c)
            else:
                assert script_of(chr(c)) == "Unknown"
    assert script_of("a") == "Latin"
    assert script_of("\u0301") == "Inherited"
    assert script_of(" ") == "Common"


def test_the_nfkc_casefold_form_is_the_derived_mapping_of_each_assigned_character() -> None:
    mapped: dict[int, str] = {}
    for first, last, fields in ucd.lines("18.0", "DerivedNormalizationProps.txt"):
        if fields[0] == "NFKC_CF":
            target = (
                "".join(chr(int(word, 16)) for word in fields[1].split()) if len(fields) > 1 else ""
            )
            for c in range(first, last + 1):
                mapped[c] = target
    assert len(mapped) > 10000
    checked = 0
    for c, target in mapped.items():
        if 0xD800 <= c < 0xE000 or unicodedata.category(chr(c)) == "Cn":
            continue
        # The property maps a character on its own, and the form maps a text, in its NFC at the end.
        assert normalize("NFKC_CASEFOLD", chr(c)) == unicodedata.normalize("NFC", target), hex(c)
        checked += 1
    assert checked > 5000


def test_the_four_forms_are_the_hosts() -> None:
    for c in SCALARS[::7]:
        text = "a" + chr(c) + "\u0301"
        for form in ("NFC", "NFD", "NFKC", "NFKD"):
            assert normalize(form, text) == unicodedata.normalize(form, text)


def test_a_text_is_in_a_form_where_the_form_makes_the_same_text() -> None:
    for form in get_args(Normalization):
        for text in ("", "abc", "ABC", "e\u0301", "\u00e9", "\ufb01", "a\u00ad", "\u1e9b\u0323"):
            assert is_normalized(form, text) == (normalize(form, text) == text), (form, text)
    assert not is_normalized("ASCII_CASEFOLD", "aB") and is_normalized("ASCII_CASEFOLD", "ab\u00c9")
    assert is_normalized("NONE", "A\u0301") and not is_normalized("NFC", "e\u0301")
    assert not is_normalized("NFKC_CASEFOLD", "A") and is_normalized("NFKC_CASEFOLD", "a")


def test_vowel_dependent_is_the_file_of_18_0_for_what_the_host_assigns_and_nothing_else() -> None:
    listed = ucd.code_points("18.0", "IndicSyllabicCategory.txt", "Vowel_Dependent")
    answered = {c for c in SCALARS if vowel_dependent(chr(c))}
    assigned = {c for c in listed if unicodedata.category(chr(c)) != "Cn"}
    assert answered == assigned
    unassigned = sorted(listed - assigned)
    # A host of 18.0 or later leaves none of them unassigned.
    assert len(unassigned) == {"15.0": 44, "15.1": 44, "16.0": 10, "17.0": 2}.get(HOST, 0)
    # A joiner before a character that is Vowel_Dependent in 18.0 and unassigned on the host is in
    # its context, as a host that knows only the assigned reads it.
    for c in unassigned:
        text = "\u0915\u094d\u200d" + chr(c)
        assert joiner_permitted(text, 2), hex(c)
    assert joiner_permitted("\u0b15\u0b4d\u200d\u0b53", 2) == (
        unicodedata.category("\u0b53") == "Cn"
    )


def test_no_script_extensions_set_empties_when_narrowed_to_a_carried_host_below_its_version() -> (
    None
):
    """Where one does, ``Unicode.script_extensions`` would answer the script alone, not the file."""
    scripts: dict[int, str] = {}
    for first, last, fields in ucd.lines("18.0", "Scripts.txt"):
        for c in range(first, last + 1):
            scripts[c] = fields[0]
    versions = list(UNICODE_VERSIONS)
    for host in versions:
        unassigned = ucd.code_points(host, "DerivedGeneralCategory.txt", "Cn")
        present = {name for c, name in scripts.items() if c not in unassigned}
        for version in versions[versions.index(host) + 1 :]:
            for c, listed in _tables(version).extensions.items():
                assert present.intersection(listed), (hex(c), version, host)
