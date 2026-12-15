"""
The properties of one character, as the host answers them where it can, and as a table of the
newest Unicode answers them where it cannot. A table serves every host: a code point that the
host's ``General_Category`` says is unassigned has the property's default, whatever the table lists.

Each ``xid_start`` and its like takes a plain ``str`` of one character, which the public functions
make of what a caller gives. Where the host answers, it answers for its own version: the
``Other_ID_Continue`` that 15.0 had is the one that ``ID_Continue`` is made of on a host of 15.0.
"""

import unicodedata
from functools import cache

from . import _ucd
from ._ranges import RangeMap, RangeSet
from ._types import JoiningType

_HOST: tuple[int, int] = (
    int(unicodedata.unidata_version.split(".")[0]),
    int(unicodedata.unidata_version.split(".")[1]),
)

ZWNJ = "\u200c"
ZWJ = "\u200d"

# U+200C, U+200D, U+30FB and U+FF65 are Other_ID_Continue from 15.1, and the host's
# ID_Continue is its own.
_ADDED_AT_15_1 = frozenset({0x200C, 0x200D, 0x30FB, 0xFF65})

_ID_START_CATEGORIES = frozenset({"Lu", "Ll", "Lt", "Lm", "Lo", "Nl"})
_ID_CONTINUE_CATEGORIES = _ID_START_CATEGORIES | {"Mn", "Mc", "Nd", "Pc"}


@cache
def _set(name: str) -> RangeSet:
    return RangeSet(getattr(_ucd, name))


@cache
def _other_id_continue() -> frozenset[int]:
    found = frozenset(_set("OTHER_ID_CONTINUE").code_points())
    return found - _ADDED_AT_15_1 if _HOST < (15, 1) else found


@cache
def _other_id_start() -> frozenset[int]:
    return frozenset(_set("OTHER_ID_START").code_points())


def xid_start(character: str) -> bool:
    # ``isidentifier`` takes an underscore as a start, which XID_Start does not.
    return character.isidentifier() and character != "_"


def xid_continue(character: str) -> bool:
    return ("a" + character).isidentifier()


def _pattern(code_point: int) -> bool:
    return code_point in _set("PATTERN_SYNTAX") or code_point in _set("PATTERN_WHITE_SPACE")


def id_start(character: str) -> bool:
    code_point = ord(character)
    if unicodedata.category(character) in _ID_START_CATEGORIES or code_point in _other_id_start():
        return not _pattern(code_point)
    return False


def id_continue(character: str) -> bool:
    code_point = ord(character)
    if (
        unicodedata.category(character) in _ID_CONTINUE_CATEGORIES
        or code_point in _other_id_start()
        or code_point in _other_id_continue()
    ):
        return not _pattern(code_point)
    return False


def default_ignorable(character: str) -> bool:
    return ord(character) in _set("DEFAULT_IGNORABLE")


def whitespace(character: str) -> bool:
    return ord(character) in _set("WHITE_SPACE")


def pattern_whitespace(character: str) -> bool:
    return ord(character) in _set("PATTERN_WHITE_SPACE")


@cache
def _listed_joining() -> dict[int, JoiningType]:
    listed: dict[int, JoiningType] = {}
    names: tuple[JoiningType, ...] = (
        "JOIN_CAUSING",
        "DUAL_JOINING",
        "LEFT_JOINING",
        "RIGHT_JOINING",
        "TRANSPARENT",
        "NON_JOINING",
    )
    for name in names:
        for code_point in _set(f"LISTED_{name}").code_points():
            listed[code_point] = name
    return listed


def joining_type(character: str) -> JoiningType:
    category = unicodedata.category(character)
    if category == "Cn":
        return "NON_JOINING"
    listed = _listed_joining().get(ord(character))
    if listed is not None:
        return listed
    return "TRANSPARENT" if category in ("Mn", "Me", "Cf") else "NON_JOINING"


def virama(character: str) -> bool:
    return unicodedata.combining(character) == 9


def vowel_dependent(character: str) -> bool:
    """``Vowel_Dependent``, which no code point is that the host leaves unassigned."""
    return unicodedata.category(character) != "Cn" and ord(character) in _set("VOWEL_DEPENDENT")


@cache
def _script_ranges() -> RangeMap:
    return RangeMap(_ucd.SCRIPTS)


def script_of(character: str) -> str:
    """The long name of the character's script, ``Unknown`` for one the host leaves unassigned."""
    if unicodedata.category(character) == "Cn":
        return "Unknown"
    number = _script_ranges().get(ord(character))
    return "Unknown" if number is None else _ucd.SCRIPT_NAMES[int(number)]


@cache
def _script_names() -> dict[str, str]:
    names = {name.lower(): name for name in _ucd.SCRIPT_NAMES}
    for word in _ucd.SCRIPT_ALIASES.split():
        alias, _, number = word.partition("=")
        names[alias] = _ucd.SCRIPT_NAMES[int(number)]
    return names


def script_named(name: str) -> str | None:
    """The long name of the script that a name, a long or a short one in any case, is of."""
    return _script_names().get(name.lower())
