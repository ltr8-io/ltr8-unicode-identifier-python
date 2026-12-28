"""
The object of one Unicode version, and what UTS #39 asks of it: ``Identifier_Status``, skeletons and
the sets that look alike, ``Script_Extensions``, and the restriction levels.

A version's tables are its own, ``Identifier_Status``, ``confusables.txt`` and
``ScriptExtensions.txt``. Every other answer that these read, the script of a character, whether it
is a default ignorable, and the forms, is the host's, as ``_properties`` and ``_forms`` give it.
"""

import importlib
import unicodedata
import warnings
from collections.abc import Iterable
from functools import cache
from typing import Any, Final, Self, cast, final

from . import _ucd
from ._profile import IdentifierProfile, Violation
from ._properties import ZWJ, ZWNJ, script_named, script_of
from ._ranges import RangeMap, RangeSet
from ._text import character as one_character
from ._text import plain
from ._types import RESTRICTION_LEVELS, UNICODE_VERSIONS, RestrictionLevel, UnicodeVersion

_NEWEST: Final = UNICODE_VERSIONS[-1]
_OLDEST: Final = UNICODE_VERSIONS[0]

# UAX #31's Table 5, in the long names. Bopomofo is one of them to 16.0 and Limited Use after.
_RECOMMENDED: Final = frozenset(
    {
        "Arabic",
        "Armenian",
        "Bengali",
        "Cyrillic",
        "Devanagari",
        "Ethiopic",
        "Georgian",
        "Greek",
        "Gujarati",
        "Gurmukhi",
        "Hangul",
        "Han",
        "Hebrew",
        "Hiragana",
        "Katakana",
        "Kannada",
        "Khmer",
        "Lao",
        "Latin",
        "Malayalam",
        "Myanmar",
        "Oriya",
        "Sinhala",
        "Tamil",
        "Telugu",
        "Thaana",
        "Thai",
        "Tibetan",
    }
)
_BOPOMOFO_RECOMMENDED: Final = ("15.0", "15.1", "16.0")
_COMMON_OR_INHERITED: Final = frozenset({"Common", "Inherited"})
_COVERING: Final = ("Jpan", "Hanb", "Kore")

_warned: set[str] = set()


def _version_of(text: str) -> tuple[int, int]:
    major, minor = text.split(".")[:2]
    return int(major), int(minor)


def _no_subclass(cls: type) -> None:
    raise TypeError(f"a {cls.__name__} cannot be subclassed")


class _Make:
    __slots__ = ()


_MAKE: Final = _Make()


@cache
def _host_scripts() -> frozenset[str]:
    """The scripts that the host assigns a character of, which a forced version may have more."""
    present: set[str] = set()
    for first, last, number in RangeMap(_ucd.SCRIPTS).entries():
        name = _ucd.SCRIPT_NAMES[int(number)]
        if name in present:
            continue
        for code_point in range(first, last + 1):
            if unicodedata.category(chr(code_point)) != "Cn":
                present.add(name)
                break
    return frozenset(present)


class _Tables:
    """What a version's three files give, each read when first asked."""

    def __init__(self, version: UnicodeVersion) -> None:
        self.version = version
        self._module = importlib.import_module(f"{__package__}._data_{version.replace('.', '_')}")
        self._allowed: RangeSet | None = None
        self._skeleton: dict[int, str] | None = None
        self._extensions: dict[int, tuple[str, ...]] | None = None

    @property
    def allowed(self) -> RangeSet:
        if self._allowed is None:
            self._allowed = RangeSet(self._module.ALLOWED)
        return self._allowed

    @property
    def skeleton(self) -> dict[int, str]:
        """The mapping of ``confusables.txt``, and from 15.1 the removal of default ignorables."""
        if self._skeleton is None:
            table: dict[int, str] = {}
            for word in self._module.CONFUSABLES.split():
                source, _, target = word.partition("=")
                table[int(source, 16)] = "".join(chr(int(hexed, 16)) for hexed in target.split(","))
            if _version_of(self.version) >= (15, 1):
                for code_point in RangeSet(_ucd.DEFAULT_IGNORABLE).code_points():
                    table[code_point] = ""
            self._skeleton = table
        return self._skeleton

    @property
    def extensions(self) -> dict[int, tuple[str, ...]]:
        if self._extensions is None:
            table: dict[int, tuple[str, ...]] = {}
            for first, last, numbers in RangeMap(self._module.EXTENSIONS).entries():
                names = tuple(_ucd.SCRIPT_NAMES[int(number)] for number in numbers.split(","))
                for code_point in range(first, last + 1):
                    table[code_point] = names
            self._extensions = table
        return self._extensions


@cache
def _tables(version: UnicodeVersion) -> _Tables:
    return _Tables(version)


@final
class Collision:
    """
    Two names of one skeleton: ``first`` is the name kept, ``second`` the name that was added.
    The library makes it.
    """

    __slots__ = ("first", "second")

    first: str
    second: str

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        if not (len(args) == 3 and not kwargs and args[0] is _MAKE):
            raise TypeError("a Collision is made by the library alone")
        made = super().__new__(cls)
        object.__setattr__(made, "first", args[1])
        object.__setattr__(made, "second", args[2])
        return made

    def __eq__(self, other: object) -> bool:
        if type(other) is not Collision:
            return NotImplemented
        return (self.first, self.second) == (other.first, other.second)

    def __hash__(self) -> int:
        return hash((Collision, self.first, self.second))

    def __repr__(self) -> str:
        return f"Collision(first={self.first!r}, second={self.second!r})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Collision does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a Collision does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return _collision, (self.first, self.second)


def _collision(first: object, second: object) -> Collision:
    for name in (first, second):
        if not issubclass(type(name), str):
            raise TypeError(f"a name must be a str, not {type(name).__name__}")
    return Collision(_MAKE, plain(first), plain(second))


@final
class ConfusableScope:
    """
    A set of names that reports a look-alike. It keeps the first name added of each skeleton, so
    its size is the number of names kept. It is made by ``Unicode.confusable_scope()``, and holds
    that ``Unicode``'s skeletons. It changes as names are added, so it is not for threads to share.
    """

    __slots__ = ("_kept", "_unicode")

    _kept: dict[str, str]
    _unicode: "Unicode"

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        made_by_unicode = len(args) == 2 and args[0] is _MAKE and type(args[1]) is Unicode
        if not made_by_unicode or kwargs:
            raise TypeError("a ConfusableScope is made by Unicode.confusable_scope()")
        made = super().__new__(cls)
        made._unicode = cast(Unicode, args[1])
        made._kept = {}
        return made

    def add(self, name: str, /) -> Collision | None:
        """
        Keeps the name unless a name with its skeleton is kept already. Where one is and it is
        another text, the answer is the name kept and the name added, which is then not kept. A
        repeat of the name kept answers None.

        Raises:
            TypeError: if the name is no ``str``.
        """
        text = plain(name)
        skeleton = self._unicode.skeleton(text)
        kept = self._kept.get(skeleton)
        if kept is None:
            self._kept[skeleton] = text
            return None
        return None if kept == text else Collision(_MAKE, kept, text)

    def look_alike(self, name: str, /) -> str | None:
        """
        The name kept whose skeleton is the name's, or None where there is none, or where it is
        the name itself, which is no look-alike of itself. It adds nothing.
        """
        text = plain(name)
        kept = self._kept.get(self._unicode.skeleton(text))
        return None if kept == text else kept

    def __len__(self) -> int:
        return len(self._kept)

    def __repr__(self) -> str:
        return f"ConfusableScope(version={self._unicode.version!r}, names={len(self._kept)})"

    def __reduce__(self) -> tuple[Any, ...]:
        return _scope, (self._unicode.version, tuple(self._kept.values()))

    def __setstate__(self, state: object) -> None:
        raise TypeError("a ConfusableScope has no state to set: it is made again by its names")


def _scope(version: UnicodeVersion, names: tuple[str, ...]) -> ConfusableScope:
    """A scope made again by adding the names it kept, as they were added."""
    if not issubclass(type(names), tuple):
        raise TypeError("the names must be a tuple of str")
    scope = Unicode.of(version).confusable_scope()
    for name in tuple.__iter__(names):
        scope.add(name)
    return scope


@final
class Unicode:
    """
    The object of one Unicode version, the way in to what UTS #39's tables answer: which characters
    are ``Identifier_Status=Allowed``, the skeleton of a text, the sets of scripts and the
    restriction levels. ``Unicode.of`` is the version a caller forces, ``Unicode.runtime()`` the
    host's, and ``Unicode.latest()`` the newest carried. The same version is the same object.

    Forcing a version changes UTS #39's tables and the rules that read them, and nothing else: the
    host answers the properties of a character, the forms and a joiner's context.
    """

    __slots__ = ("_version",)

    _version: UnicodeVersion

    def __init_subclass__(cls, **kwargs: object) -> None:
        _no_subclass(cls)

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        if not (len(args) == 1 and not kwargs and type(args[0]) is _Version):
            raise TypeError("a Unicode is made by Unicode.of, runtime or latest")
        made = super().__new__(cls)
        object.__setattr__(made, "_version", args[0].version)
        return made

    @classmethod
    def of(cls, version: UnicodeVersion, /) -> "Unicode":
        """
        The object of one version carried: ``'15.0'``, ``'15.1'``, ``'16.0'``, ``'17.0'`` or
        ``'18.0'``.

        Raises:
            TypeError: if the version is no ``str``.
            ValueError: if it is none carried.
        """
        if not issubclass(type(version), str):
            raise TypeError(f"the version must be a str, not {type(version).__name__}")
        name = plain(version)
        for known in UNICODE_VERSIONS:
            if known == name:
                return _instance(known)
        raise ValueError("the version is none of " + ", ".join(UNICODE_VERSIONS))

    @classmethod
    def runtime(cls) -> "Unicode":
        """
        The object of the host's version, ``unicodedata.unidata_version``. On a host of a version
        that is not carried it is the newest carried that is not newer than the host's, or the
        oldest where there is none, and warns once, through ``warnings``.
        """
        host = unicodedata.unidata_version
        wanted = _version_of(host)
        chosen: UnicodeVersion = _OLDEST
        for known in UNICODE_VERSIONS:
            if _version_of(known) <= wanted:
                chosen = known
        if _version_of(chosen) != wanted and host not in _warned:
            _warned.add(host)
            warnings.warn(
                f"the host carries Unicode {host}, which this library does not; "
                f"it judges by {chosen}",
                RuntimeWarning,
                stacklevel=2,
            )
        return _instance(chosen)

    @classmethod
    def latest(cls) -> "Unicode":
        """The object of the newest version carried, 18.0."""
        return _instance(_NEWEST)

    @property
    def version(self) -> UnicodeVersion:
        """The version, as its text: ``'16.0'``."""
        return self._version

    def is_identifier_allowed(self, character: str, /) -> bool:
        """Whether the character is ``Identifier_Status=Allowed`` of this version."""
        return ord(one_character(character)) in _tables(self._version).allowed

    def skeleton(self, text: str, /) -> str:
        """
        The skeleton of UTS #39 section 4, ``internalSkeleton``: the text in NFD; from 15.1 the
        default ignorable code points removed; each character left replaced by what
        ``confusables.txt`` maps it to; and the whole in NFD again. Case is not folded, and text is
        taken in the order it is stored.

        Raises:
            TypeError: if the text is no ``str``.
        """
        value = plain(text)
        mapped = unicodedata.normalize("NFD", value).translate(_tables(self._version).skeleton)
        return unicodedata.normalize("NFD", mapped)

    def confusable(self, first: str, second: str, /) -> bool:
        """Whether the two texts have the same skeleton and are not the same text."""
        one = plain(first)
        two = plain(second)
        return one != two and self.skeleton(one) == self.skeleton(two)

    def confusable_scope(self) -> ConfusableScope:
        """A new, empty ``ConfusableScope`` of this version's skeletons."""
        return ConfusableScope(_MAKE, self)

    def first_collision(self, names: Iterable[str], /) -> Collision | None:
        """
        The first two names of the list that collide: what ``ConfusableScope.add`` first answers,
        with the names added in order. The list is read as far as that, and no further.

        Raises:
            TypeError: if the list is a ``str``, which is no list of names, or holds something
                that is no ``str``.
        """
        if issubclass(type(names), str):
            raise TypeError("the names must be an iterable of str, and not one str")
        scope = ConfusableScope(_MAKE, self)
        for name in names:
            found = scope.add(name)
            if found is not None:
                return found
        return None

    def restricted_character(self, text: str, profile: IdentifierProfile, /) -> Violation | None:
        """
        The first character that is not ``Identifier_Status=Allowed`` and that the profile does not
        add, as a ``Violation`` of the rule ``RESTRICTED_CHARACTER`` with its index and code point,
        or None. U+200C and U+200D are passed over, since a violation of the profile judges them.

        Raises:
            TypeError: if the text is no ``str`` or the profile no ``IdentifierProfile``.
        """
        value = plain(text)
        _check_profile(profile)
        found = self._restricted(value, profile)
        if found is None:
            return None
        return Violation._of("RESTRICTED_CHARACTER", found, value[found])

    def _restricted(self, text: str, profile: IdentifierProfile) -> int | None:
        allowed = _tables(self._version).allowed
        for index, mark in enumerate(text):
            if mark in (ZWNJ, ZWJ):
                continue
            if ord(mark) not in allowed and not profile.adds(mark):
                return index
        return None

    def script_extensions(self, character: str, /) -> frozenset[str]:
        """
        The set of scripts that this version's ``ScriptExtensions.txt`` lists for the character,
        by their long names, or its ``Script`` alone where it lists none. A script that no
        character of the host has is left out of a listed set, and a set it leaves empty is as if
        the file did not list the character.
        """
        return self._extensions(one_character(character))

    def _extensions(self, mark: str) -> frozenset[str]:
        listed = _tables(self._version).extensions.get(ord(mark))
        if listed is not None:
            if _version_of(self._version) > _version_of(unicodedata.unidata_version):
                present = _host_scripts()
                listed = tuple(name for name in listed if name in present)
            if listed:
                return frozenset(listed)
        return frozenset({script_of(mark)})

    def _script_set(
        self, mark: str, memo: dict[str, frozenset[str] | None]
    ) -> frozenset[str] | None:
        """The augmented script set of UTS #39 section 5.1, or None for every script."""
        if mark in memo:
            return memo[mark]
        found = self._extensions(mark)
        result: frozenset[str] | None
        if found & _COMMON_OR_INHERITED:
            result = None
        else:
            more = set(found)
            if "Han" in found:
                more.update(("Hanb", "Jpan", "Kore"))
            if "Hiragana" in found or "Katakana" in found:
                more.add("Jpan")
            if "Hangul" in found:
                more.add("Kore")
            if "Bopomofo" in found:
                more.add("Hanb")
            if _version_of(self._version) >= (18, 0) and ("Han" in found or "Latin" in found):
                more.add("Hntl")
            result = frozenset(more)
        memo[mark] = result
        return result

    def scripts(self, text: str, /) -> frozenset[str]:
        """
        The scripts of the text: the union of the ``Script_Extensions`` of its characters, without
        those whose set holds Common or Inherited.

        Raises:
            TypeError: if the text is no ``str``.
        """
        found: set[str] = set()
        for mark in set(plain(text)):
            extensions = self._extensions(mark)
            if not extensions & _COMMON_OR_INHERITED:
                found |= extensions
        return frozenset(found)

    def restriction_level(
        self, text: str, /, profile: IdentifierProfile | None = None
    ) -> RestrictionLevel:
        """
        The restriction level of the text by its scripts, UTS #39 section 5.2: ``ASCII_ONLY`` where
        every character is below U+0080, ``SINGLE_SCRIPT`` where some script is in the augmented set
        of every character, ``HIGHLY_RESTRICTIVE`` where, of the characters whose set has no Latin,
        one of Jpan, Hanb or Kore is in every set, ``MODERATELY_RESTRICTIVE`` where one recommended
        script other than Latin, Cyrillic and Greek is, and otherwise ``MINIMALLY_RESTRICTIVE``.
        That is the scripts alone, and never ``UNRESTRICTED``. With a profile, it is
        ``UNRESTRICTED`` where the text has a restricted character under that profile.

        Raises:
            TypeError: if the text is no ``str`` or the profile no ``IdentifierProfile``.
        """
        value = plain(text)
        if profile is not None:
            _check_profile(profile)
            if self._restricted(value, profile) is not None:
                return "UNRESTRICTED"
        return self._level(value)

    def _level(self, text: str) -> RestrictionLevel:
        if text.isascii():
            return "ASCII_ONLY"
        memo: dict[str, frozenset[str] | None] = {}
        sets = [s for mark in text if (s := self._script_set(mark, memo)) is not None]
        if not sets or frozenset.intersection(*sets):
            return "SINGLE_SCRIPT"
        rest = [s for s in sets if "Latin" not in s]
        common = frozenset.intersection(*rest) if rest else frozenset()
        if any(name in common for name in _COVERING):
            return "HIGHLY_RESTRICTIVE"
        recommended = (
            _RECOMMENDED | {"Bopomofo"} if self._version in _BOPOMOFO_RECOMMENDED else _RECOMMENDED
        )
        if any(
            name in recommended and name not in ("Latin", "Cyrillic", "Greek") for name in common
        ):
            return "MODERATELY_RESTRICTIVE"
        return "MINIMALLY_RESTRICTIVE"

    def admits(
        self,
        level: RestrictionLevel,
        text: str,
        /,
        *,
        also: Iterable[Iterable[str]] | None = None,
        profile: IdentifierProfile | None = None,
    ) -> bool:
        """
        Whether the level admits the text. Alone, the text's level is that one or a tighter one,
        and the last two levels admit every text. With ``also``, a collection of combinations of
        scripts, it is admitted too where one combination covers it: shares a script with the
        ``Script_Extensions`` of every character whose set is not every script, and an empty
        combination covers only a text of no character. ``ASCII_ONLY`` admits ASCII alone, whatever
        is listed. With a profile, alone, and but for ``UNRESTRICTED`` where the text has no
        restricted character under the profile, and it is not asked whether the text is an
        identifier of the profile. ``also`` and ``profile`` are never given together.

        Raises:
            TypeError: if the text is no ``str``, a name no ``str`` or the profile no
                ``IdentifierProfile``.
            ValueError: if the level or a script is none, or both ``also`` and ``profile`` are
                given.
        """
        wanted = _check_level(level)
        value = plain(text)
        if also is not None and profile is not None:
            raise ValueError("also and profile are given together")
        combinations = None if also is None else _combinations(also)
        if profile is not None:
            _check_profile(profile)
        if wanted == "UNRESTRICTED":
            return True
        if profile is not None and self._restricted(value, profile) is not None:
            return False
        if RESTRICTION_LEVELS.index(self._level(value)) <= RESTRICTION_LEVELS.index(wanted):
            return True
        if wanted == "ASCII_ONLY" or combinations is None:
            return False
        return any(self._covers(combination, value) for combination in combinations)

    def _covers(self, combination: frozenset[str], text: str) -> bool:
        if not combination:
            return text == ""
        for mark in set(text):
            extensions = self._extensions(mark)
            if extensions & _COMMON_OR_INHERITED:
                continue
            if not extensions & combination:
                return False
        return True

    def __eq__(self, other: object) -> bool:
        if type(other) is not Unicode:
            return NotImplemented
        return self._version == other._version

    def __hash__(self) -> int:
        return hash((Unicode, self._version))

    def __repr__(self) -> str:
        return f"Unicode.of({self._version!r})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a Unicode does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a Unicode does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return Unicode.of, (self._version,)


class _Version:
    __slots__ = ("version",)

    def __init__(self, version: UnicodeVersion) -> None:
        self.version = version


@cache
def _instance(version: UnicodeVersion) -> Unicode:
    return Unicode(_Version(version))


def _check_profile(profile: object) -> None:
    if type(profile) is not IdentifierProfile:
        raise TypeError(f"profile must be an IdentifierProfile, not {type(profile).__name__}")


def _check_level(level: object) -> RestrictionLevel:
    if not issubclass(type(level), str):
        raise TypeError(f"the level must be a str, not {type(level).__name__}")
    name = plain(level)
    for known in RESTRICTION_LEVELS:
        if known == name:
            return known
    raise ValueError("the level is none of " + ", ".join(RESTRICTION_LEVELS))


def _combinations(given: Iterable[Iterable[str]]) -> list[frozenset[str]]:
    found = []
    for combination in given:
        names: set[str] = set()
        for name in combination:
            if not issubclass(type(name), str):
                raise TypeError(f"a script must be a str, not {type(name).__name__}")
            long = script_named(plain(name))
            if long is None:
                raise ValueError("a script is none that the Unicode Character Database names")
            names.add(long)
        found.append(frozenset(names))
    return found


def restricts_scripts(level: RestrictionLevel, /) -> bool:
    """
    Whether the level restricts the scripts of a text: all but ``MINIMALLY_RESTRICTIVE`` and
    ``UNRESTRICTED``.

    Raises:
        TypeError: if the level is no ``str``.
        ValueError: if it is none of the six.
    """
    return RESTRICTION_LEVELS.index(_check_level(level)) < 4


def restricts_characters(level: RestrictionLevel, /) -> bool:
    """Whether the level restricts the characters of a text: all but ``UNRESTRICTED``."""
    return RESTRICTION_LEVELS.index(_check_level(level)) < 5
