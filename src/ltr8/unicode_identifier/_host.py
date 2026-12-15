"""The functions of one character that the library gives, each of the host's version of Unicode."""

from . import _properties as props
from ._text import character as one
from ._text import plain
from ._types import JoiningType


def is_xid_start(character: str, /) -> bool:
    """
    Whether the character is ``XID_Start``, as ``str.isidentifier`` of the host has it. U+005F is
    no ``XID_Start``.

    Raises:
        TypeError: if the argument is no ``str``.
        ValueError: if it is not of one character.
    """
    return props.xid_start(one(character))


def is_xid_continue(character: str, /) -> bool:
    """
    Whether the character is ``XID_Continue``, as the host has it. U+200C, U+200D, U+30FB and
    U+FF65 are none on a host of Unicode 15.0, where the standard has them none.
    """
    return props.xid_continue(one(character))


def is_id_start(character: str, /) -> bool:
    """Whether the character is ``ID_Start``, made of the host's categories and the tables."""
    return props.id_start(one(character))


def is_id_continue(character: str, /) -> bool:
    """Whether the character is ``ID_Continue``, as ``is_xid_continue`` says of a host of 15.0."""
    return props.id_continue(one(character))


def is_default_ignorable(character: str, /) -> bool:
    """Whether the character is ``Default_Ignorable_Code_Point``, unassigned ones among them."""
    return props.default_ignorable(one(character))


def is_whitespace(character: str, /) -> bool:
    """Whether the character is ``White_Space``."""
    return props.whitespace(one(character))


def is_pattern_whitespace(character: str, /) -> bool:
    """Whether the character is ``Pattern_White_Space``."""
    return props.pattern_whitespace(one(character))


def joining_type(character: str, /) -> JoiningType:
    """
    The ``Joining_Type`` of the character, by ``ArabicShaping.txt``: ``'NON_JOINING'``,
    ``'JOIN_CAUSING'``, ``'DUAL_JOINING'``, ``'LEFT_JOINING'``, ``'RIGHT_JOINING'`` or
    ``'TRANSPARENT'``. A character that it does not list is transparent where its category is Mn,
    Me or Cf, and non-joining otherwise, and so is one that the host leaves unassigned.
    """
    return props.joining_type(one(character))


def is_virama(character: str, /) -> bool:
    """Whether the character's ``Canonical_Combining_Class`` is 9, Virama."""
    return props.virama(one(character))


def script_of(character: str, /) -> str:
    """
    The long name of the ``Script`` of the character, as ``'Old_Italic'``, or ``'Unknown'`` for one
    that the host leaves unassigned.
    """
    return props.script_of(one(character))


def script_named(name: str, /) -> str | None:
    """
    The long name of the script that a name is of, which may be the long name or the short one, in
    any case, or None where it names none.

    Raises:
        TypeError: if the name is no ``str``.
    """
    return props.script_named(plain(name))
