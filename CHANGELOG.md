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
  and no longer of the text. A text is read in this order: the input ceiling, a lone surrogate,
  marks in a row, the form, `min_length` and then `max_length` on the value, and the profile. `e`
  and U+0301 are two code points, `NFC` makes one, and a `max_length` of 1 admits them; 128 soft
  hyphens under `NFKC_CASEFOLD` are none, and a `min_length` of 1 refuses them. A lone
  surrogate is refused for itself and never for a length, whatever the options. The message of an
  `IdentifierConstraintError` says `the value`, where it said `the text`
  ([ltr8-io/ltr8-unicode-identifier#30](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/30),
  [#62](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/62)).
- More than 30 marks in a row, counted in the text as it is written and before any form, is refused
  as a limit: an `IdentifierLimitError` whose `limit` is `'MARKS_IN_A_ROW'`, `bound` 30 and
  `index` that of the run's first mark, in code points of the text passed. A mark is a character
  of category `Mn`, `Mc` or `Me` of the host's Unicode, or U+FF9E or U+FF9F; a
  `Default_Ignorable_Code_Point` that is no mark neither counts nor ends a run, and anything else
  ends it. No option moves it, and it holds under every form, `NONE` and `ASCII_CASEFOLD` among
  them. A text is judged for the input ceiling, then a lone surrogate, then marks in a row, then
  the form. `Limit` gains `'MARKS_IN_A_ROW'`; a caller that matches every limit keeps a default arm
  ([ltr8-io/ltr8-unicode-identifier#34](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/34)).
- The dearest text at the input ceiling no longer depends on the host's sort. On CPython 3.12.0,
  whose sort is quadratic, it was a letter and 8,191 marks in descending runs of 24 combining
  classes, or U+0F81 repeated: 64 to 66 ms under any form that normalizes. That text is refused
  now, in 0.02 ms, and no sort is over more than 63 non-starters in a row. The dearest is U+FDFA
  under `NFKC`, about 6.7 ms on 3.12.0 and 6.5 ms on 3.15.3. `python scripts/measure.py --ceiling`
  times U+1F82 followed by 30 of U+0344, repeated, which reaches 63, and the README states the
  figures. A parser is held to linear time on every host, and `normalize`, `skeleton`, `violation`
  and `is_normalized`, which have no limit on marks, still carry the host's cost. The conformance
  suite is read at hub commit `863ef28`.
- The base of every refusal is `IdentifierParserError`, a `ValueError`, named after the parser that
  raises it, and no longer `IdentifierError`. It is an `IdentifierSyntaxError`, an
  `IdentifierConstraintError` or an `IdentifierLimitError`, and no other; a later version may add a
  kind, so a caller keeps a default arm. An `IdentifierConstraintError` carries `bound`, the figure
  the value's length was held to, which was `limit`; the constructor takes it as its second
  argument, as before
  ([ltr8-io/ltr8-unicode-identifier#62](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/62)).
- A refusal holds a rule and an index into the text passed, and nothing else. An
  `IdentifierSyntaxError` loses `in_value`, from its attributes, its constructor, its `args` and its
  message, which no longer ends `counted in the value that the form made of the text`. Its `index`
  is into the text that was passed, in code points from its start and not from `pos`, whether or
  not the form changed the text: the start of the character written whose form holds the character
  refused, a run that the form composes or reorders as one being answered by its start. An empty
  value is refused at the start of the part read. A caller who wants the value asks `normalize` of
  the profile's form, and the index into it of `IdentifierProfile.violation`. The index is found
  in O(log n) normalizations of a prefix of the text
  ([ltr8-io/ltr8-unicode-identifier#58](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/58)).

The first implementation: the profiles and the parser of UAX #31, the normalization forms of UAX #15
with `NFKC_Casefold`, and the skeletons, confusables and restriction levels of UTS #39.

A parser's `min_length` and `max_length` count code points, 256 by default and 2,048 at most: a
character is one however many octets it has, and so is a lone surrogate. An
`IdentifierConstraintError` says `code points`. The package depends on `ltr8-unicode-units` 1.0
and below 2, of the ltr8 family, which counts a length. A refusal holds no character of the text,
written, escaped or named, and an index into the value that the form made stays as the hub's cases
state it ([#55](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/55),
[#58](https://github.com/ltr8-io/ltr8-unicode-identifier/issues/58)).
