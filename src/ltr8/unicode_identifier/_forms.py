"""
The seven forms. NFC, NFD, NFKC and NFKD are the host's. ``NFKC_CASEFOLD`` is UAX #44's
``NFKC_CF`` mapping of each character of the text in NFD, and then the whole in NFC, from a table of
the newest Unicode that gives each character the value it has on the host: one that the host leaves
unassigned is itself, but for the default ignorables, which are removed assigned or not.
``ASCII_CASEFOLD`` lowers ``A`` to ``Z`` and changes nothing else.
"""

import re
import unicodedata
from functools import cache

from . import _ucd
from ._ranges import RangeMap
from ._text import plain
from ._types import NORMALIZATIONS, Normalization

_UPPER = re.compile("[A-Z]")
_LOWER_OF_ASCII = {code: code + 32 for code in range(ord("A"), ord("Z") + 1)}


@cache
def _nfkc_casefold_table() -> dict[int, str]:
    """The characters that ``NFKC_CF`` changes on the host, each with what it becomes."""
    table: dict[int, str] = {}
    for first, last, target in RangeMap(_ucd.NFKC_CF).entries():
        replacement = "".join(chr(int(hexed, 16)) for hexed in target.split(",") if hexed)
        for code_point in range(first, last + 1):
            # A default ignorable is removed whether the host assigns it or not. Any other
            # character that the host does not assign is the property's default: itself.
            if not replacement or unicodedata.category(chr(code_point)) != "Cn":
                table[code_point] = replacement
    return table


def check_form(form: object) -> Normalization:
    """The form, or the caller's error."""
    if not issubclass(type(form), str):
        raise TypeError(f"the form must be a str, not {type(form).__name__}")
    # A subclass of ``str`` may compare as it likes.
    name = plain(form)
    for known in NORMALIZATIONS:
        if known == name:
            return known
    raise ValueError("the form is none of " + ", ".join(NORMALIZATIONS))


def apply(form: Normalization, text: str) -> str:
    """``text`` in the form, the same object where it is in the form already. ``text`` is plain."""
    if form == "NONE":
        return text
    if form == "NFKC_CASEFOLD":
        decomposed = unicodedata.normalize("NFD", text)
        return unicodedata.normalize("NFC", decomposed.translate(_nfkc_casefold_table()))
    if form == "ASCII_CASEFOLD":
        return text.translate(_LOWER_OF_ASCII) if _UPPER.search(text) is not None else text
    return unicodedata.normalize(form, text)


def is_form(form: Normalization, text: str) -> bool:
    """Whether the form of ``text`` is the same text, which an empty one always is."""
    if form == "NONE":
        return True
    if form == "NFKC_CASEFOLD":
        return apply(form, text) == text
    if form == "ASCII_CASEFOLD":
        return _UPPER.search(text) is None
    return unicodedata.is_normalized(form, text)


def normalize(form: Normalization, text: str, /) -> str:
    """
    The text in the form, as UAX #15 and the Unicode Standard's D147 say.

    The seven forms are ``'NONE'``, ``'NFC'``, ``'NFD'``, ``'NFKC'``, ``'NFKD'``,
    ``'NFKC_CASEFOLD'`` and ``'ASCII_CASEFOLD'``. A text that is in the form is answered as it is.
    The host's own ``unicodedata.normalize`` is quadratic in a run of marks, and in U+0F81, on
    CPython 3.12.0, 3.13.0 and 3.14.0, and linear on 3.12.16, 3.15.3 and the others measured. The
    library adds no limit of its own.

    Raises:
        TypeError: if the text or the form is no ``str``.
        ValueError: if the form is none of the seven.
    """
    return apply(check_form(form), plain(text))


def is_normalized(form: Normalization, text: str, /) -> bool:
    """
    Whether the text is in the form.

    Raises:
        TypeError: if the text or the form is no ``str``.
        ValueError: if the form is none of the seven.
    """
    return is_form(check_form(form), plain(text))
