"""
What a caller's text and index are taken as. A ``str`` subclass may override every method, so a
text is taken once as the plain ``str`` it holds, by ``str``'s own methods, before any operator
runs on it. Its type is asked of ``type``, and not of ``isinstance``, which asks an object's
``__class__`` where its type is no ``str``, and which that object may answer as it likes.
"""

from typing import cast


def plain(text: object) -> str:
    """The caller's text as a plain ``str``, which is the same object where it is one already."""
    if type(text) is str:
        return text
    if not issubclass(type(text), str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    # ``str.__str__`` of a subclass is a copy that is a plain ``str``, made by no method of the
    # subclass's: neither its ``__str__``, nor its ``__eq__`` or ``__hash__`` when it is judged.
    return str.__str__(text)


def character(given: object) -> str:
    """A ``str`` of one character, plain."""
    value = plain(given)
    if len(value) != 1:
        raise ValueError(f"a character is a str of one character, not of {len(value)}")
    return value


def position(given: object, name: str) -> int:
    """An index or an option as a plain ``int``, of which a ``bool`` is none."""
    if type(given) is bool or not issubclass(type(given), int):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    # An ``int`` subclass may compare as it likes, so what is held is the plain number.
    return int.__index__(cast(int, given))
