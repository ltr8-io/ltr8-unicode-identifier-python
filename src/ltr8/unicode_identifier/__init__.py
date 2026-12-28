"""
Unicode identifiers and their security: the profiles of UAX #31 and a format that reads and writes
identifiers, the normalization forms of UAX #15 and ``NFKC_Casefold``, and the skeletons,
confusables and restriction levels of UTS #39.

A host answers what it can. The properties of a character and the four forms are
``unicodedata``'s and ``str.isidentifier``'s, so of the version of Unicode that the interpreter
carries: 15.0 on Python 3.12, 15.1 on 3.13, 16.0 on 3.14 and 17.0 on 3.15. What UTS #39 gives a
version of its own is asked of a ``Unicode``, the host's by default, or one that a caller forces.

The package is ``ltr8.unicode_identifier``.
"""

from ._errors import (
    IdentifierConstraintError,
    IdentifierLimitError,
    IdentifierParserError,
    IdentifierSyntaxError,
)
from ._format import IdentifierFormat, IdentifierValue
from ._forms import is_normalized, normalize
from ._host import (
    is_default_ignorable,
    is_id_continue,
    is_id_start,
    is_pattern_whitespace,
    is_virama,
    is_whitespace,
    is_xid_continue,
    is_xid_start,
    joining_type,
    script_named,
    script_of,
)
from ._joiners import joiner_permitted
from ._profile import IdentifierProfile, IncoherentProfileError, Violation
from ._properties import ZWJ, ZWNJ
from ._types import (
    RESTRICTION_LEVELS,
    UNICODE_VERSIONS,
    Base,
    Constraint,
    JoiningType,
    Limit,
    Normalization,
    RestrictionLevel,
    Rule,
    UnicodeVersion,
)
from ._unicode import (
    Collision,
    ConfusableScope,
    Unicode,
    restricts_characters,
    restricts_scripts,
)

__all__ = [
    "RESTRICTION_LEVELS",
    "UNICODE_VERSIONS",
    "ZWJ",
    "ZWNJ",
    "Base",
    "Collision",
    "ConfusableScope",
    "Constraint",
    "IdentifierConstraintError",
    "IdentifierFormat",
    "IdentifierLimitError",
    "IdentifierParserError",
    "IdentifierProfile",
    "IdentifierSyntaxError",
    "IdentifierValue",
    "IncoherentProfileError",
    "JoiningType",
    "Limit",
    "Normalization",
    "RestrictionLevel",
    "Rule",
    "Unicode",
    "UnicodeVersion",
    "Violation",
    "is_default_ignorable",
    "is_id_continue",
    "is_id_start",
    "is_normalized",
    "is_pattern_whitespace",
    "is_virama",
    "is_whitespace",
    "is_xid_continue",
    "is_xid_start",
    "joiner_permitted",
    "joining_type",
    "normalize",
    "restricts_characters",
    "restricts_scripts",
    "script_named",
    "script_of",
]

# Shown, and pickled, by the name a caller imports it by.
for _public in (
    Collision,
    ConfusableScope,
    IdentifierConstraintError,
    IdentifierFormat,
    # Nested, and found by the package and ``__qualname__``: ``IdentifierFormat.ReadRefusal``.
    IdentifierFormat.ReadRefusal,
    IdentifierFormat.WriteRefusal,
    IdentifierLimitError,
    IdentifierParserError,
    IdentifierProfile,
    IdentifierSyntaxError,
    IdentifierValue,
    IncoherentProfileError,
    Unicode,
    Violation,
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
    restricts_characters,
    restricts_scripts,
    script_named,
    script_of,
):
    _public.__module__ = __name__
del _public
