# Changelog

What each version of `ltr8-unicode-identifier` changed. Its `MAJOR.MINOR` is the project's, the same
in every port; its patch is this port's own.

## Unreleased

## 1.1.0 - 2026-12-17

The first release. It answers the profiles and the parser of UAX #31, the normalization forms of
UAX #15 with `NFKC_Casefold`, and the skeletons, confusables and restriction levels of UTS #39. The
package depends on `ltr8-unicode-units` 1.0 and below 2, of the ltr8 family, which counts a length.

The parser, whose refusals hold a rule and an index into the text passed and nothing else:

- **Lengths.** `min_length` and `max_length` count the code points of the value that the profile's
  form makes, 256 by default and 2,048 at most. A character is one however many octets it has, and
  so is a lone surrogate. `e` and U+0301 are two code points, `NFC` makes one, and a `max_length`
  of 1 admits them; 128 soft hyphens under `NFKC_CASEFOLD` are none, and a `min_length` of 1
  refuses them. An `IdentifierConstraintError` says `code points` and `the value`.
- **Order.** A text is judged for the input ceiling, then a lone surrogate, then marks in a row,
  then the form, then `min_length` and `max_length` on the value, then the profile. A lone
  surrogate is refused for itself and never for a length, whatever the options.
- **Limits that no option moves.** A text of more than 8,192 code points, counted before its form,
  is an `IdentifierLimitError` whose `limit` is `'INPUT_LENGTH'`, `bound` 8,192 and `index` that of
  the 8,193rd code point. More than 30 marks in a row, counted in the text as it is written and
  under every form, `NONE` and `ASCII_CASEFOLD` among them, is one whose `limit` is
  `'MARKS_IN_A_ROW'`, `bound` 30 and `index` that of the run's first mark. A mark is a character
  of category `Mn`, `Mc` or `Me` of the host's Unicode, or U+FF9E or U+FF9F; a
  `Default_Ignorable_Code_Point` that is no mark neither counts nor ends a run, and anything else
  ends it. `Limit` names the limits, and a caller that matches every limit keeps a default arm
  ([ltr8-io/ltr8-unicode-identifier#30](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/30),
  [#34](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/34)).
- **The base of every refusal** is `IdentifierParserError`, a `ValueError`. It is an
  `IdentifierSyntaxError`, an `IdentifierConstraintError` or an `IdentifierLimitError`, and no
  other; a later version may add a kind, so a caller keeps a default arm. An
  `IdentifierConstraintError` carries `bound`, the figure the value's length was held to
  ([#62](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/62)).
- **An index into the caller's text.** An `IdentifierSyntaxError` is a rule and an `index` in code
  points from the start of the text passed and not from `pos`, whether or not the form changed the
  text: the start of the character written whose form holds the character refused, a run that the
  form composes or reorders as one being answered by its start. An empty value is refused at the
  start of the part read. A caller who wants the value asks `normalize` of the profile's form, and
  the index into it of `IdentifierProfile.violation`. The index is found in O(log n)
  normalizations of a prefix of the text
  ([#58](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/58)).
- **Cost.** A parser is held to linear time on every host, since no sort is over more than 63
  non-starters in a row. The dearest text at the input ceiling is U+FDFA under `NFKC`, about 6.7 ms
  on CPython 3.12.0 and 6.5 ms on 3.15.3. `python scripts/measure.py --ceiling` times U+1F82
  followed by 30 of U+0344, repeated, which reaches 63, and the README states the figures.
  `normalize`, `skeleton`, `violation` and `is_normalized` have no limit on marks, and carry the
  host's cost.

A refusal holds no character of the text, written, escaped or named
([#55](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/55)). The conformance suite is
read at hub commit `863ef28`.
