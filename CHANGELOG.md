# Changelog

What each version of `ltr8-unicode-identifier` changed. Its `MAJOR.MINOR` is the project's, the same
in every port; its patch is this port's own.

## Unreleased

- A text of more than 8,192 code points, counted before its form is applied, is refused as a
  limit: an `IdentifierLimitError`, a new kind beside `IdentifierSyntaxError` and
  `IdentifierConstraintError`, whose `limit` is `'INPUT_LENGTH'`, `bound` 8,192 and `index` that of
  the 8,193rd code point, in the text passed. No option moves it. It is judged before anything else
  of the text, and a caller that matches every kind of `IdentifierParserError` keeps a default arm,
  since a later version may add one. `Limit` names the limits.
- `min_length` and `max_length` count the code points of the value that the profile's form makes,
  and no longer of the text. A text is read in this order: the input ceiling, a lone surrogate, the
  form, `min_length` and then `max_length` on the value, and the profile. `e` and U+0301 are two
  code points, `NFC` makes one, and a `max_length` of 1 admits them; 128 soft hyphens under
  `NFKC_CASEFOLD` are none, and a `min_length` of 1 refuses them. A lone surrogate is refused for
  itself and never for a length, whatever the options. The message of an
  `IdentifierConstraintError` says `the value`, where it said `the text`
  ([ltr8-io/ltr8-unicode-identifier#30](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/30),
  [#62](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/62)).
- The dearest text at the input ceiling depends on the host. On CPython 3.12.0, whose sort is
  quadratic, it is a letter and 8,191 marks in descending runs of 24 combining classes, or U+0F81
  repeated: 64 to 66 ms under any form that normalizes. On 3.15.3 it is U+FDFA under `NFKC`, about
  5 ms. `python scripts/measure.py --ceiling` times the marks, and the README states the figures.
  The conformance suite is read at hub commit `627fdd6`.
- The base of every refusal is `IdentifierParserError`, a `ValueError`, named after the parser that
  raises it, and no longer `IdentifierError`. It is an `IdentifierSyntaxError`, an
  `IdentifierConstraintError` or an `IdentifierLimitError`, and no other; a later version may add a
  kind, so a caller keeps a default arm. An `IdentifierConstraintError` carries `bound`, the figure
  the value's length was held to, which was `limit`; the constructor takes it as its second
  argument, as before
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
