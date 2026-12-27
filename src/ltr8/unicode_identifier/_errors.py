"""
The refusals of a format, of a read and of a write. A refusal holds nothing of the text: its
message, its ``args`` and its pickle are made of the rule, an index and the bound, and a constructor
judges each, so a pickle that was tampered with is refused as a call of the constructor would be. A
refusal is of one of three kinds, none a kind of another: syntax, a constraint that an option
moves, and a limit that none does.
"""

from typing import Any, get_args

from ._text import plain, position
from ._types import Constraint, Limit, Rule

# The rules that a format gives. NOT_NORMALIZED cannot arise: the value of a text is in the form.
_FORMAT_RULES: tuple[Rule, ...] = (
    "EMPTY",
    "NOT_START_CHARACTER",
    "JOINER_OUT_OF_CONTEXT",
    "MEDIAL_AFTER_MEDIAL",
    "NOT_IDENTIFIER_CHARACTER",
    "MEDIAL_AT_END",
)
_CONSTRAINTS: tuple[Constraint, ...] = get_args(Constraint)
_LIMITS: tuple[Limit, ...] = get_args(Limit)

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
    if not issubclass(type(given), str):
        raise TypeError(f"the rule must be a str, not {type(given).__name__}")
    name = plain(given)
    for rule in allowed:
        if rule == name:
            return rule
    raise ValueError("the rule is none that applies")


class IdentifierParserError(ValueError):
    """
    Raised by every read and write of a format that refuses a text, by the library's own refusals;
    the name is kept from 1.1. It is an ``IdentifierSyntaxError``, an ``IdentifierConstraintError``
    or an ``IdentifierLimitError``, none a kind of another. A later version may add a kind, so a
    caller keeps a default arm.
    """


class IdentifierSyntaxError(IdentifierParserError):
    """
    Raised when a text is no identifier of the format's profile.

    A refusal holds nothing of the text: ``str(error)`` is for reading and may be logged whatever
    the text, since it holds an index and words of the library's and no character; no attribute
    holds the text or the value that its form made; ``__context__`` and ``__cause__`` are None. The
    traceback of an error that was caught holds the frames that raised it, as any exception's does.
    A caller who wants the value asks ``normalize`` of the profile's form, and the index into it
    from ``violation`` of the profile.

    Attributes:
        rule: Why the text is no identifier: ``'EMPTY'``, ``'NOT_START_CHARACTER'``,
            ``'JOINER_OUT_OF_CONTEXT'``, ``'MEDIAL_AFTER_MEDIAL'``, ``'NOT_IDENTIFIER_CHARACTER'``
            or ``'MEDIAL_AT_END'``.
        index: Where, in code points, as an ``int`` for every rule: into the text that was passed,
            counted from the start of the text and not from ``pos``, and never into the value that
            the form made. Where the form changed the text, it is the start of the character
            written whose form holds the character refused, so that a run that the form composes
            or reorders as one is answered by its start. An ``'EMPTY'`` value is refused at the
            start of the part read.
    """

    rule: Rule
    index: int

    def __init__(self, rule: Rule, index: int) -> None:
        checked = check_rule(rule, _FORMAT_RULES)
        at = position(index, "index")
        if at < 0:
            raise ValueError("the index is below 0")
        super().__init__(checked, at)
        self.rule = checked
        self.index = at

    def __reduce__(self) -> tuple[Any, ...]:
        # By the constructor alone, which judges each argument: no state is set after it.
        return type(self), self.args

    def __setstate__(self, state: object) -> None:
        raise TypeError("an IdentifierSyntaxError has no state to set")

    def __str__(self) -> str:
        return message_of(self.rule, self.index)


class IdentifierConstraintError(IdentifierParserError):
    """
    Raised when the value that a format's form makes of a text is shorter than the ``min_length`` of
    the format or longer than its ``max_length``, in code points. It says that the format declines
    the length, and nothing of what the text holds. It holds nothing of the text, as an
    ``IdentifierSyntaxError`` does not.

    Attributes:
        constraint: The option broken, ``'MIN_LENGTH'`` or ``'MAX_LENGTH'``. ``'MAX_LENGTH'`` is
            also the default maximum, where none is set.
        bound: The figure the value's length was held to: the value of that option, which is the
            default where none was set. It is the bound and nothing of the text.
        count: The code points of the value that was held to the bound: of the value the form
            made of the range read, or of the text to write. ``None`` where the error was made
            with none. It is a count and nothing of the text.
    """

    constraint: Constraint
    bound: int
    count: int | None

    def __init__(self, constraint: Constraint, bound: int, count: int | None = None) -> None:
        if not issubclass(type(constraint), str):
            raise TypeError(f"the constraint must be a str, not {type(constraint).__name__}")
        name = plain(constraint)
        known = [c for c in _CONSTRAINTS if c == name]
        if not known:
            raise ValueError("the constraint is neither MIN_LENGTH nor MAX_LENGTH")
        held = position(bound, "bound")
        if held < 0:
            raise ValueError("the bound is below 0")
        counted = None if count is None else position(count, "count")
        if counted is not None and counted < 0:
            raise ValueError("the count is below 0")
        super().__init__(known[0], held, counted)
        self.constraint = known[0]
        self.bound = held
        self.count = counted

    def __reduce__(self) -> tuple[Any, ...]:
        return type(self), self.args

    def __setstate__(self, state: object) -> None:
        raise TypeError("an IdentifierConstraintError has no state to set")

    def __str__(self) -> str:
        if self.constraint == "MIN_LENGTH":
            return f"the value is of fewer code points than min_length {self.bound}"
        return f"the value is of more code points than max_length {self.bound}"


class IdentifierLimitError(IdentifierParserError):
    """
    Raised when a text passes a limit that no option moves, so that its receiver stores the value
    another way or reads it with another reader. It holds nothing of the text: ``str(error)`` is
    safe to log, and holds the figure, an index and words of the library's.

    Attributes:
        limit: Which limit.

            - ``'INPUT_LENGTH'``: the text, counted before its form is applied, is of more than
              8,192 code points. It is judged before anything else of the text, whether or not the
              text is an identifier, and whatever ``max_length`` is.
            - ``'MARKS_IN_A_ROW'``: the text, as it is written and before its form is applied, has
              more than 30 marks in a row. A mark is a character of ``General_Category`` ``Mn``,
              ``Mc`` or ``Me``, or U+FF9E or U+FF9F; a ``Default_Ignorable_Code_Point`` that is no
              mark neither counts nor ends a run, and anything else does. It is judged after the
              input ceiling and a lone surrogate, and before the form, under every form and
              whatever the profile and the lengths are.
        bound: The limit's figure, 8,192 for ``'INPUT_LENGTH'`` and 30 for ``'MARKS_IN_A_ROW'``. It
            is the bound and nothing of the text.
        index: Where the limit was passed, in code points, as an ``int``: for ``'INPUT_LENGTH'`` the
            8,193rd code point of the text read, and for ``'MARKS_IN_A_ROW'`` the first mark of the
            run. It is into the text that was passed, from its start and not from ``pos``, as every
            index is.
    """

    limit: Limit
    bound: int
    index: int

    def __init__(self, limit: Limit, bound: int, index: int) -> None:
        if not issubclass(type(limit), str):
            raise TypeError(f"the limit must be a str, not {type(limit).__name__}")
        name = plain(limit)
        known = [candidate for candidate in _LIMITS if candidate == name]
        if not known:
            raise ValueError("the limit is neither INPUT_LENGTH nor MARKS_IN_A_ROW")
        held = position(bound, "bound")
        if held < 0:
            raise ValueError("the bound is below 0")
        at = position(index, "index")
        if at < 0:
            raise ValueError("the index is below 0")
        super().__init__(known[0], held, at)
        self.limit = known[0]
        self.bound = held
        self.index = at

    def __reduce__(self) -> tuple[Any, ...]:
        return type(self), self.args

    def __setstate__(self, state: object) -> None:
        raise TypeError("an IdentifierLimitError has no state to set")

    def __str__(self) -> str:
        if self.limit == "MARKS_IN_A_ROW":
            return (
                f"the text has more than {self.bound} marks in a row, a limit that no option "
                f"moves, and the run starts at index {self.index}"
            )
        return (
            f"the text is of more than {self.bound} code points, the input ceiling that no option "
            f"moves, and the code point at index {self.index} is the first past it"
        )
