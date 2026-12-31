# Changelog

What each version of `ltr8-unicode-identifier` changed. Its `MAJOR.MINOR` is the project's, the same
in every port; its patch is this port's own.

## Unreleased

## 1.2.0 - YYYY-MM-DD

- **Breaking: `IdentifierParser` is removed**, and `IdentifierFormat` takes its place
  (ltr8-io/ltr8-io-standards#99). Gone are `IdentifierParser(profile, min_length=, max_length=)`,
  `parse`, `try_parse`, `is_valid`, `refusal`, `profile`, `min_length` and `max_length` of a parser.
  `README.md`, Moving from 1.1, gives the call that replaces each. A format reads every text a
  parser of the same options read, to the same identifier, and refuses every other with the same
  error, the same rule and the same index. `refusal`, which answered the error in place of raising
  it, has no successor: a caller catches the error of `read`, or gives a refusal of its
  own.
- **Breaking: the profile is given by keyword**: `IdentifierFormat(profile=...)`, and it is
  `IdentifierProfile()` where none is given.
- **Breaking: `IdentifierConstraintError.args` hold three, `(constraint, bound, count)`**, where in
  1.1 they held two, `(constraint, bound)`. A caller that unpacked them, `constraint, bound =
  error.args`, unpacks three, or reads `error.constraint` and `error.bound`; one that compared
  `args` with a pair compares a triple. An error made with two arguments, as 1.1 made it, has
  `args` of `(constraint, bound, None)`.
- **Added: `IdentifierFormat`**, which reads and writes an identifier of one profile under one set
  of options.
  - `IdentifierFormat(*, profile, min_length, max_length, read_refusal, write_refusal)`, each by
    keyword, and `IdentifierFormat.STANDARD`, the format of none, UAX #31's default identifier in
    `NFC`. `profile`, `min_length` and `max_length` answer what is in force, given or by default.
  - `read` answers the identifier, `read_str` the text as given and `read_value` what
    an `IdentifierValue` given at the read makes of the text, its range and the identifier;
    `try_read`, `try_read_str` and `try_read_value` answer `None` in place of a refusal,
    and `is_valid` a `bool`. Each takes a whole text or the range `pos` and `endpos` of one, as
    `re.Pattern.match` does. A value function that answers `None` is a `TypeError`.
  - `write` answers a text that `read_str` reads, as it is given, and refuses one it would
    refuse; `is_writable` answers whether it would, of a whole text or of the range `pos` and
    `endpos` of one. An identifier that a form lengthened to more than 30 marks in a row is read
    and not written, the owner's choice of 2026-12-16; the text it was read from is written.
  - `IdentifierFormat.ReadRefusal` has `syntax`, `length` and `limit`, each handed the very text the
    read was given, its range and the format, and answering the exception to raise; `syntax` is
    handed the value the form made and the index in it, where the form changed the range, and
    `None` for both where it did not. `IdentifierFormat.WriteRefusal` has the same three, handed
    the caller's own text, and `length` no text. `DEFAULT_READ_REFUSAL` and
    `DEFAULT_WRITE_REFUSAL` answer the library's errors. A refusal of the caller's is part of the
    format's equality. The two protocols are shown and pickled by the package's name,
    `ltr8.unicode_identifier.IdentifierFormat.ReadRefusal`, as `inspect.signature` of the format
    shows them.
  - The quiet reads, `is_valid` and `is_writable` raise no exception in the library's frames
    and call no refusal.
- **Added: `IdentifierConstraintError.count`**, the code points of the value held to the bound: of
  the value the form made of the range read, or of the text to write. It is the third argument,
  `IdentifierConstraintError(constraint, bound, count=None)`, and the third of `args` (the break
  above); a caller that makes one with two arguments has a `count` of `None`. Its message is
  unchanged.
- **Changed: no method of a `str` subclass is called** by a read, a write or a check, and a name
  given as an option is made the plain `str` it holds by `str.__str__` before it is judged. A type
  is asked of `type()` and not of `isinstance`, so an object that is no `str` but whose
  `__class__` says it is one is a `TypeError`, as it was in 1.1 by another path.
- **Changed: an object posing as a `Violation`, an `IdentifierProfile`, a `Collision` or a
  `Unicode`**, one whose `__class__` says it is one, compares unequal to it, where in 1.1 `==` and
  `!=` raised `AttributeError`; so does one posing as an `IdentifierFormat`. An object posing as an
  `int` for a length, `pos` or `endpos` is a `TypeError` with the library's message, and one posing
  as a tuple of `Violation` is refused by `IncoherentProfileError`, which in 1.1 took it. An object
  posing as a `str` is taken by `first_collision` as the iterable it is, where in 1.1 it was refused
  as one `str`: its names are read where it iterates, and it is the host's `TypeError` where it
  does not.
- **Changed: the hub's suite is read at commit `ec686f6`**, in place of `9e02ea5`, written to
  version 3 of the case format, by the reader every Python port shares. Its 2,478 cases, 267 more
  than at `9e02ea5`, hold the write of each text, the count of each refusal for a length, and the
  identifier read, written; the library answers each as stated. The pin is `HUB_PIN` of
  `scripts/fetch-references.sh`, which fetches the hub's data and the suite into `.suite/`.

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
