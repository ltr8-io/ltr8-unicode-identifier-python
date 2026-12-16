# Changelog

What each version of `ltr8-unicode-identifier` changed. Its `MAJOR.MINOR` is the project's, the same
in every port; its patch is this port's own.

## Unreleased

- The base of every refusal is `IdentifierParserError`, a `ValueError`, named after the parser that
  raises it, and no longer `IdentifierError`. It is an `IdentifierSyntaxError` or an
  `IdentifierConstraintError`, and no other; a later version may add a kind, so a caller keeps a
  default arm. An `IdentifierConstraintError` carries `bound`, the figure the text's length was
  held to, which was `limit`; the constructor takes it as its second argument, as before. The hub's
  conformance suite is read at commit `b0f9174`
  ([ltr8-io/ltr8-unicode-identifier#62](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/62)).

The first implementation: the profiles and the parser of UAX #31, the normalization forms of UAX #15
with `NFKC_Casefold`, and the skeletons, confusables and restriction levels of UTS #39.

A parser's `min_length` and `max_length` count code points, 256 by default and 2,048 at most: a
character is one however many octets it has, and so is a lone surrogate. An
`IdentifierConstraintError` says `code points`. The package depends on `ltr8-unicode-units` 1.0
and below 2, of the ltr8 family, which counts a length. A refusal holds no character of the text,
written, escaped or named, and an index into the value that the form made stays as the hub's cases
state it ([#55](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/55),
[#58](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/58)).
