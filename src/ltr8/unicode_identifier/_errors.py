"""
The refusals of a parser. A refusal holds nothing of the text: its message, its ``args`` and its
pickle are made of the rule, an index, the bound and a flag, and a constructor judges each, so a
pickle that was tampered with is refused as a call of the constructor would be.
"""

from typing import Any, get_args

from ._text import plain, position
from ._types import Constraint, Rule

# The rules that a parser gives. NOT_NORMALIZED cannot arise: the value of a text is in the form.
_PARSER_RULES: tuple[Rule, ...] = (
    "EMPTY",
    "NOT_START_CHARACTER",
    "JOINER_OUT_OF_CONTEXT",
    "MEDIAL_AFTER_MEDIAL",
    "NOT_IDENTIFIER_CHARACTER",
    "MEDIAL_AT_END",
)
_CONSTRAINTS: tuple[Constraint, ...] = get_args(Constraint)

_MESSAGES: dict[Rule, str] = {
    "EMPTY": "the value has no character, and an identifier has one at least",
    "NOT_NORMALIZED": "the text is not in the form of the profile",
    "NOT_START_CHARACTER": "the character at index {0} does not start an identifier",
    "JOINER_OUT_OF_CONTEXT": "the joiner at index {0} stands in no context that UTS #39 permits",
    "MEDIAL_AFTER_MEDIAL": "the medial character at index {0} follows another",
    "NOT_IDENTIFIER_CHARACTER": "the character at index {0} is neither a continue nor a medial one",
    "MEDIAL_AT_END": "the medial character at index {0} ends the identifier",
    "RESTRICTED_CHARACTER": "the character at index {0} is restricted by UTS #39",
    "EMPTY_START_SET": "no character starts an identifier of the profile",
    "MEDIAL_ALSO_START_OR_CONTINUE": "a medial character is also a start or a continue one",
    "INVISIBLE_ADDITION": "a character that cannot be seen is added to the profile",
}


def message_of(rule: Rule, index: int | None) -> str:
    """The words of a rule, which hold an index and no character of any text."""
    return _MESSAGES[rule].format(index)


def check_rule(given: object, allowed: tuple[Rule, ...]) -> Rule:
    if not isinstance(given, str):
        raise TypeError(f"the rule must be a str, not {type(given).__name__}")
    name = plain(given)
    for rule in allowed:
        if rule == name:
            return rule
    raise ValueError("the rule is none that applies")


class IdentifierParserError(ValueError):
    """
    Raised by every read of a parser that refuses a text. It is an ``IdentifierSyntaxError`` or an
    ``IdentifierConstraintError``, neither a kind of the other.
    """


class IdentifierSyntaxError(IdentifierParserError):
    """
    Raised when a text is no identifier of the parser's profile.

    A refusal holds nothing of the text: ``str(error)`` is for reading and may be logged whatever
    the text, since it holds an index and words of the library's and no character; no attribute
    holds the text or the value that its form made; ``__context__`` and ``__cause__`` are None. The
    traceback of an error that was caught holds the frames that raised it, as any exception's does.
    A caller who wants the value asks ``normalize`` of the profile's form.

    Attributes:
        rule: Why the text is no identifier: ``'EMPTY'``, ``'NOT_START_CHARACTER'``,
            ``'JOINER_OUT_OF_CONTEXT'``, ``'MEDIAL_AFTER_MEDIAL'``, ``'NOT_IDENTIFIER_CHARACTER'``
            or ``'MEDIAL_AT_END'``.
        index: Where, in code points, as an ``int`` for every rule. Where ``in_value`` is false it
            is into the text that was passed, from its start and not from ``pos``. Where it is true
            it is into the value that the profile's form made of the text or of the part of it
            that was read, from 0.
        in_value: Whether the form changed the text, so that ``index`` is into what it made. It
            is false for a lone surrogate, which is refused before the form is applied.
    """

    rule: Rule
    index: int
    in_value: bool

    def __init__(self, rule: Rule, index: int, in_value: bool = False) -> None:
        checked = check_rule(rule, _PARSER_RULES)
        at = position(index, "index")
        if at < 0:
            raise ValueError("the index is below 0")
        if not isinstance(in_value, bool):
            raise TypeError(f"in_value must be a bool, not {type(in_value).__name__}")
        super().__init__(checked, at, in_value)
        self.rule = checked
        self.index = at
        self.in_value = in_value

    def __reduce__(self) -> tuple[Any, ...]:
        # By the constructor alone, which judges each argument: no state is set after it.
        return type(self), self.args

    def __setstate__(self, state: object) -> None:
        raise TypeError("an IdentifierSyntaxError has no state to set")

    def __str__(self) -> str:
        message = message_of(self.rule, self.index)
        if self.in_value:
            message += ", counted in the value that the form made of the text"
        return message


class IdentifierConstraintError(IdentifierParserError):
    """
    Raised when a text is shorter than the ``min_length`` of a parser or longer than its
    ``max_length``, in code points. It says that the parser declines the length, and nothing
    of what the text holds. It holds nothing of the text, as an ``IdentifierSyntaxError`` does not.

    Attributes:
        constraint: The option broken, ``'MIN_LENGTH'`` or ``'MAX_LENGTH'``. ``'MAX_LENGTH'`` is
            also the default maximum, where none is set.
        bound: The figure the text's length was held to: the value of that option, which is the
            default where none was set. It is the bound and nothing of the text.
    """

    constraint: Constraint
    bound: int

    def __init__(self, constraint: Constraint, bound: int) -> None:
        if not isinstance(constraint, str):
            raise TypeError(f"the constraint must be a str, not {type(constraint).__name__}")
        name = plain(constraint)
        known = [c for c in _CONSTRAINTS if c == name]
        if not known:
            raise ValueError("the constraint is neither MIN_LENGTH nor MAX_LENGTH")
        held = position(bound, "bound")
        if held < 0:
            raise ValueError("the bound is below 0")
        super().__init__(known[0], held)
        self.constraint = known[0]
        self.bound = held

    def __reduce__(self) -> tuple[Any, ...]:
        return type(self), self.args

    def __setstate__(self, state: object) -> None:
        raise TypeError("an IdentifierConstraintError has no state to set")

    def __str__(self) -> str:
        if self.constraint == "MIN_LENGTH":
            return f"the text is of fewer code points than min_length {self.bound}"
        return f"the text is of more code points than max_length {self.bound}"
