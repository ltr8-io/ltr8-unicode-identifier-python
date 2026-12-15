"""UTS #39: the skeleton, a scope of names, scripts, restriction levels and the joiner contexts."""

import copy
import pickle
import subprocess
import sys
import unicodedata
import warnings
from typing import Any

import pytest

from ltr8.unicode_identifier import (
    RESTRICTION_LEVELS,
    UNICODE_VERSIONS,
    Collision,
    ConfusableScope,
    IdentifierProfile,
    Unicode,
    joiner_permitted,
    normalize,
    restricts_characters,
    restricts_scripts,
    script_named,
)
from ltr8.unicode_identifier._unicode import _scope
from tests import LONE
from tests.test_profile import _Forged

PAYPAL = "p\u0430ypal"


def test_one_version_is_one_object() -> None:
    for version in UNICODE_VERSIONS:
        assert Unicode.of(version) is Unicode.of(version)
        assert Unicode.of(version).version == version
        assert repr(Unicode.of(version)) == f"Unicode.of({version!r})"
        assert pickle.loads(pickle.dumps(Unicode.of(version))) is Unicode.of(version)
        assert copy.deepcopy(Unicode.of(version)) is Unicode.of(version)
    assert Unicode.latest() is Unicode.of("18.0")
    assert (
        Unicode.of("15.0") != Unicode.of("15.1") and len({*map(Unicode.of, UNICODE_VERSIONS)}) == 5
    )


def test_a_version_that_is_none_is_refused() -> None:
    for bad, error in (
        ("14.0", ValueError),
        ("15", ValueError),
        (15.0, TypeError),
        (None, TypeError),
    ):
        with pytest.raises(error):
            Unicode.of(bad)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Unicode()
    with pytest.raises(TypeError, match="cannot be subclassed"):

        class Own(Unicode):  # type: ignore[misc]
            pass


def test_the_runtime_is_the_newest_version_the_host_carries() -> None:
    host = unicodedata.unidata_version[:-2]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert Unicode.runtime() is Unicode.of(host)  # type: ignore[arg-type]


def test_a_host_the_library_does_not_carry_is_judged_by_the_version_below_once() -> None:
    code = (
        "import unicodedata, warnings\n"
        "unicodedata.unidata_version = '16.5.0'\n"
        "from ltr8.unicode_identifier import Unicode\n"
        "with warnings.catch_warnings(record=True) as seen:\n"
        "    warnings.simplefilter('always')\n"
        "    a, b = Unicode.runtime(), Unicode.runtime()\n"
        "assert a is b is Unicode.of('16.0'), (a, b)\n"
        "assert len(seen) == 1 and issubclass(seen[0].category, RuntimeWarning), seen\n"
        "assert '16.5.0' in str(seen[0].message) and '16.0' in str(seen[0].message)\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, 'src')\n{code}"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def test_a_skeleton_folds_look_alikes_and_takes_the_form_first() -> None:
    unicode = Unicode.of("16.0")
    assert unicode.skeleton(PAYPAL) == unicode.skeleton("paypal") == "paypal"
    assert unicode.skeleton("") == ""
    assert unicode.skeleton("\u00e9") == unicodedata.normalize("NFD", "\u00e9")
    assert unicode.skeleton("0") == "O" and unicode.skeleton("rn") == "rn"
    assert unicode.skeleton("m") == "rn" and unicode.skeleton("\u0131") == "i"
    assert unicode.skeleton(f"a{LONE}") == f"a{LONE}"
    assert type(unicode.skeleton("abc")) is str


def test_a_skeleton_of_a_str_subclass_is_the_str_it_holds() -> None:
    class Own(str):
        def translate(self, table: Any) -> str:
            return "own"

        def __iter__(self) -> Any:
            return iter("x")

    assert Unicode.of("16.0").skeleton(Own(PAYPAL)) == "paypal"
    assert Unicode.of("16.0").confusable(Own(PAYPAL), "paypal")


def test_two_names_are_confusable_when_their_skeletons_are_the_same_and_they_differ() -> None:
    unicode = Unicode.of("17.0")
    assert unicode.confusable(PAYPAL, "paypal")
    assert not unicode.confusable("paypal", "paypal")
    assert not unicode.confusable("paypal", "paypa1x")
    assert not unicode.confusable("", "")


def test_a_scope_keeps_the_first_name_of_each_skeleton() -> None:
    scope = Unicode.of("17.0").confusable_scope()
    assert len(scope) == 0 and scope.add("paypal") is None and len(scope) == 1
    assert scope.look_alike("paypal") is None
    assert scope.look_alike(PAYPAL) == "paypal"
    assert len(scope) == 1
    collision = scope.add(PAYPAL)
    assert collision is not None and (collision.first, collision.second) == ("paypal", PAYPAL)
    assert len(scope) == 1 and scope.look_alike(PAYPAL) == "paypal"
    assert scope.add("paypal") is None and len(scope) == 1
    assert scope.add("other") is None and len(scope) == 2
    assert repr(scope) == "ConfusableScope(version='17.0', names=2)"


def test_the_first_collision_of_a_list_is_the_second_name_of_a_skeleton() -> None:
    unicode = Unicode.of("16.0")
    assert unicode.first_collision([]) is None
    assert unicode.first_collision(["a", "b", "a"]) is None
    found = unicode.first_collision(["x", "paypal", "y", PAYPAL, "paypal"])
    assert found is not None and (found.first, found.second) == ("paypal", PAYPAL)
    assert found == unicode.first_collision(iter(["x", "paypal", "y", PAYPAL]))
    assert hash(found) == hash(unicode.first_collision(["paypal", PAYPAL]))
    assert pickle.loads(pickle.dumps(found)) == found
    with pytest.raises(TypeError):
        unicode.first_collision(["a", 1])  # type: ignore[list-item]
    with pytest.raises(TypeError):
        unicode.first_collision("abc")  # a str is a list of characters, and no list of names


def test_a_scope_pickles_by_its_names_and_a_collision_cannot_be_made() -> None:
    scope = Unicode.of("16.0").confusable_scope()
    scope.add("paypal")
    remade = pickle.loads(pickle.dumps(scope))
    assert isinstance(remade, ConfusableScope) and len(remade) == 1
    assert remade.look_alike(PAYPAL) == "paypal"
    assert copy.deepcopy(scope).look_alike(PAYPAL) == "paypal"
    with pytest.raises(TypeError):
        ConfusableScope()
    with pytest.raises(TypeError):
        Collision("a", "b")
    with pytest.raises(AttributeError):
        scope.extra = 1  # type: ignore[attr-defined]
    with pytest.raises(TypeError, match="cannot be subclassed"):

        class Own(Collision):  # type: ignore[misc]
            pass


def test_the_scripts_of_a_text_leave_out_common_and_inherited() -> None:
    unicode = Unicode.of("16.0")
    assert unicode.scripts("abc") == {"Latin"}
    assert unicode.scripts("a1 -") == {"Latin"}
    assert unicode.scripts(PAYPAL) == {"Latin", "Cyrillic"}
    assert unicode.scripts("") == frozenset()
    assert unicode.script_extensions("\u0951") >= {"Devanagari", "Bengali"}
    assert unicode.script_extensions("a") == {"Latin"}
    assert unicode.script_extensions("\u3001") >= {"Han", "Hiragana", "Katakana"}


def test_a_restriction_level_follows_the_scripts() -> None:
    unicode = Unicode.of("16.0")
    cases = {
        "abc": "ASCII_ONLY",
        "\u00e9": "SINGLE_SCRIPT",
        PAYPAL: "MINIMALLY_RESTRICTIVE",
        "a\u3042": "HIGHLY_RESTRICTIVE",  # Latin with Hiragana: Japanese
        "a\u4e00": "HIGHLY_RESTRICTIVE",
        "\u4e00\u3042\u30a2": "SINGLE_SCRIPT",
        "a\u0e01": "MODERATELY_RESTRICTIVE",  # Latin with Thai
        "\u0e01\u0e01": "SINGLE_SCRIPT",
        "": "ASCII_ONLY",
    }
    for text, level in cases.items():
        assert unicode.restriction_level(text) == level, text
    assert unicode.restriction_level("a1\u00e9") == "SINGLE_SCRIPT"


def test_a_level_admits_a_text_of_its_level_or_tighter() -> None:
    unicode = Unicode.of("16.0")
    for level in RESTRICTION_LEVELS:
        wanted = RESTRICTION_LEVELS.index(level)
        for text in ("abc", "\u00e9", PAYPAL):
            actual = RESTRICTION_LEVELS.index(unicode.restriction_level(text))
            assert unicode.admits(level, text) == (actual <= wanted or wanted >= 4), (level, text)
    assert restricts_scripts("HIGHLY_RESTRICTIVE") and not restricts_scripts("UNRESTRICTED")
    assert restricts_characters("UNRESTRICTED") is False
    assert restricts_characters("ASCII_ONLY")


def test_a_combination_that_covers_a_text_lets_a_level_admit_it() -> None:
    unicode = Unicode.of("16.0")
    assert not unicode.admits("SINGLE_SCRIPT", PAYPAL)
    assert unicode.admits("SINGLE_SCRIPT", PAYPAL, also=[["Latin", "Cyrillic"]])
    assert not unicode.admits("SINGLE_SCRIPT", PAYPAL, also=[["Latin", "Greek"]])
    assert not unicode.admits("ASCII_ONLY", PAYPAL, also=[["Latin", "Cyrillic"]])
    assert unicode.admits("SINGLE_SCRIPT", "", also=[[]])
    assert not unicode.admits("SINGLE_SCRIPT", PAYPAL, also=[[]])
    with pytest.raises(ValueError, match="script"):
        unicode.admits("SINGLE_SCRIPT", "a", also=[["Nonesuch"]])
    with pytest.raises(ValueError, match="together"):
        unicode.admits("SINGLE_SCRIPT", "a", also=[["Latin"]], profile=IdentifierProfile())
    with pytest.raises(ValueError, match="level"):
        unicode.admits("NOPE", "a")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        unicode.admits("SINGLE_SCRIPT", "a", also=[[1]])  # type: ignore[list-item]


def test_a_profile_restricts_a_text_to_the_allowed_characters_and_what_it_adds() -> None:
    unicode = Unicode.of("16.0")
    profile = IdentifierProfile(start_add="_")
    assert unicode.restricted_character("abc", profile) is None
    found = unicode.restricted_character("a\u0488b", profile)
    assert found is not None
    assert (found.rule, found.index, found.code_point) == ("RESTRICTED_CHARACTER", 1, "\u0488")
    assert unicode.restriction_level("a\u0488b", profile) == "UNRESTRICTED"
    assert not unicode.admits("MINIMALLY_RESTRICTIVE", "a\u0488b", profile=profile)
    assert unicode.admits("MINIMALLY_RESTRICTIVE", "abc", profile=profile)
    # A character the profile adds is not restricted, nor is a joiner, which has its own rule.
    added = IdentifierProfile(start_add="\u0488")
    assert unicode.restricted_character("a\u0488b", added) is None
    assert unicode.restricted_character("a\u200cb", profile) is None
    assert unicode.restricted_character("", profile) is None


@pytest.mark.parametrize(
    ("text", "index", "permitted"),
    [
        ("\u0628\u200c\u064e\u0628", 1, True),  # A1 with a transparent mark after the joiner
        ("\u0628\u200c\u0628", 1, True),
        ("\u0628\u200c ", 1, False),
        ("a\u200cb", 1, False),
        ("\u0915\u094d\u200c\u0915", 2, True),  # A2: letter, virama, ZWNJ, letter
        ("\u0915\u094d\u200d\u0915", 2, True),  # B: letter, virama, ZWJ
        ("\u0915\u094d\u200d", 2, True),
        ("\u0915\u200d", 1, False),
        ("\u0915\u094d\u200d\u0301", 2, True),
        ("a", 0, False),
    ],
)
def test_a_joiner_is_permitted_in_the_contexts_of_uts_39(
    text: str, index: int, permitted: bool
) -> None:
    assert joiner_permitted(text, index) is permitted


def test_a_joiner_asks_a_character_of_the_text_and_is_held_to_one_script() -> None:
    with pytest.raises(IndexError):
        joiner_permitted("a", 1)
    with pytest.raises(IndexError):
        joiner_permitted("a", -1)
    with pytest.raises(TypeError):
        joiner_permitted("a", "0")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        joiner_permitted(b"a", 0)  # type: ignore[arg-type]
    # Devanagari letters with a Bengali virama stand in two scripts.
    assert not joiner_permitted("\u0915\u09cd\u200d\u0915", 2)


def test_a_script_is_named_by_its_long_or_short_name_and_none_by_another() -> None:
    assert script_named("Latin") == script_named("latn") == script_named("LATN") == "Latin"
    assert script_named("Old_Italic") == script_named("Ital") == "Old_Italic"
    assert script_named("Nonesuch") is None and script_named("") is None
    with pytest.raises(TypeError):
        script_named(1)  # type: ignore[arg-type]


def test_the_first_collision_is_found_where_it_is_met_and_the_rest_is_not_read() -> None:
    unicode = Unicode.of("16.0")
    read: list[object] = []

    def names() -> Any:
        for name in ("x", "paypal", "y", PAYPAL, 5, "never"):
            read.append(name)
            yield name

    found = unicode.first_collision(names())
    assert found is not None and (found.first, found.second) == ("paypal", PAYPAL)
    assert read == ["x", "paypal", "y", PAYPAL]  # the 5 that would be refused is not reached
    assert unicode.first_collision(["paypal", PAYPAL, 5]) is not None  # type: ignore[list-item]
    with pytest.raises(TypeError):
        unicode.first_collision(["paypal", 5, PAYPAL])  # type: ignore[list-item]


def test_a_scope_is_made_by_its_unicode_and_a_pickle_of_one_cannot_be_forged() -> None:
    unicode = Unicode.of("16.0")
    for given in ((unicode,), (unicode, unicode), ("16.0",), ()):
        with pytest.raises(TypeError, match=r"Unicode\.confusable_scope"):
            ConfusableScope(*given)
    scope = unicode.confusable_scope()
    scope.add("paypal")
    for state in ({"_kept": {"x": "y"}}, (None, {"_kept": {"x": "y"}}), "x"):
        with pytest.raises(TypeError, match="no state"):
            pickle.loads(pickle.dumps(_Forged(_scope, ("16.0", ("a",)), state)))
    for arguments in (
        ("99.0", ("a",)),
        ("16.0", ["a"]),
        ("16.0", (1,)),
        (16.0, ()),
        ("16.0", "ab"),
    ):
        with pytest.raises((TypeError, ValueError)):
            pickle.loads(pickle.dumps(_Forged(_scope, arguments)))
    remade = pickle.loads(pickle.dumps(_Forged(_scope, ("16.0", ("paypal", "other")))))
    assert len(remade) == 2 and remade.look_alike(PAYPAL) == "paypal"


def test_a_text_of_common_and_inherited_characters_alone_is_of_a_single_script() -> None:
    unicode = Unicode.of("16.0")
    for text in ("\u2603", "\u2603\u2604", "\u20ac1"):
        assert unicode.scripts(text) == frozenset()
        assert unicode.restriction_level(text) == "SINGLE_SCRIPT"
    assert unicode.restriction_level("a\u2603") == "SINGLE_SCRIPT"
    assert unicode.restriction_level("a") == "ASCII_ONLY"


def test_a_text_with_halves_that_come_together_is_answered_with_the_halves_apart() -> None:
    # U+D834, U+200C, U+DD5E: a string of UTF-16 meets U+1D15E once the joiner is gone, and a
    # ``str`` keeps two lone surrogates, as the Go does (docs/differences.md in the hub).
    halves = chr(0xD834) + "\u200c" + chr(0xDD5E)
    apart = chr(0xD834) + chr(0xDD5E)
    assert len(apart) == 2 and apart != "\U0001d15e"
    assert normalize("NFKC_CASEFOLD", halves) == apart
    for version in ("15.1", "16.0", "17.0", "18.0"):
        assert Unicode.of(version).skeleton(halves) == apart
    assert Unicode.of("15.0").skeleton(halves) == halves
