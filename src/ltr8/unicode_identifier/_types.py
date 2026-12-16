"""The names that a value of the library is, each a ``Literal`` so that a caller can annotate it."""

from typing import Literal, TypeAlias, get_args

UnicodeVersion: TypeAlias = Literal["15.0", "15.1", "16.0", "17.0", "18.0"]
Normalization: TypeAlias = Literal[
    "NONE", "NFC", "NFD", "NFKC", "NFKD", "NFKC_CASEFOLD", "ASCII_CASEFOLD"
]
Base: TypeAlias = Literal["XID", "ID", "ASCII", "NONE"]
# A minor version may add a rule; a caller that matches every rule keeps a default arm.
Rule: TypeAlias = Literal[
    "EMPTY",
    "NOT_NORMALIZED",
    "NOT_START_CHARACTER",
    "JOINER_OUT_OF_CONTEXT",
    "MEDIAL_AFTER_MEDIAL",
    "NOT_IDENTIFIER_CHARACTER",
    "MEDIAL_AT_END",
    "RESTRICTED_CHARACTER",
    "EMPTY_START_SET",
    "MEDIAL_ALSO_START_OR_CONTINUE",
    "INVISIBLE_ADDITION",
]
JoiningType: TypeAlias = Literal[
    "NON_JOINING",
    "JOIN_CAUSING",
    "DUAL_JOINING",
    "LEFT_JOINING",
    "RIGHT_JOINING",
    "TRANSPARENT",
]
RestrictionLevel: TypeAlias = Literal[
    "ASCII_ONLY",
    "SINGLE_SCRIPT",
    "HIGHLY_RESTRICTIVE",
    "MODERATELY_RESTRICTIVE",
    "MINIMALLY_RESTRICTIVE",
    "UNRESTRICTED",
]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal["MIN_LENGTH", "MAX_LENGTH"]
# A limit is a bound that no option moves. A minor version may add one; a caller that matches every
# limit keeps a default arm.
Limit: TypeAlias = Literal["INPUT_LENGTH", "MARKS_IN_A_ROW"]

UNICODE_VERSIONS: tuple[UnicodeVersion, ...] = get_args(UnicodeVersion)
NORMALIZATIONS: tuple[Normalization, ...] = get_args(Normalization)
BASES: tuple[Base, ...] = get_args(Base)
RESTRICTION_LEVELS: tuple[RestrictionLevel, ...] = get_args(RestrictionLevel)
RULES: tuple[Rule, ...] = get_args(Rule)
JOINING_TYPES: tuple[JoiningType, ...] = get_args(JoiningType)
