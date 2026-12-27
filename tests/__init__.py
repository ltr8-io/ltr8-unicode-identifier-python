"""The tests of ltr8-unicode-identifier."""

import sys

from ltr8.unicode_identifier import IdentifierFormat, IdentifierParserError

# A lone surrogate is made, and never written in a source file.
LONE = chr(0xD800)
LONE_LOW = chr(0xDFFF)


def refusal_of(
    fmt: IdentifierFormat, text: str, pos: int = 0, endpos: int = sys.maxsize
) -> IdentifierParserError | None:
    """The library's refusal that a read of the format raises, or None where the text reads."""
    try:
        fmt.read_identifier(text, pos, endpos)
    except IdentifierParserError as error:
        return error
    return None
