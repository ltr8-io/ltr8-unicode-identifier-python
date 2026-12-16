# ltr8-unicode-identifier-python

Unicode identifiers and their security for Python: the profiles and the parser of UAX #31, the
normalization forms of UAX #15 with `NFKC_Casefold`, and the skeletons, confusables and restriction
levels of UTS #39.

It is the Python port of the ltr8-unicode-identifier project, one library in several languages,
whose hub is [ltr8-io/ltr8-unicode-identifier](https://github.com/ltr8-io/ltr8-unicode-identifier).
The documentation of the ltr8 libraries is published at https://ltr8.io.

It is a library of identifiers, and not of names for any one language's grammar: a profile says
which characters start an identifier, which continue it, which stand only between two others, and
what form a value is made in. It is not a lexer, and it does not decide what a program does with
two names that look alike. It reads a `str`, and its one dependency is of the same family.

Nothing is released. The version on `main` is a development one, and PyPI refuses the package.

## Requirements

Python 3.12 or later, and one dependency,
[ltr8-unicode-units](https://github.com/ltr8-io/ltr8-unicode-units-python), 1.0 and below 2, which
counts a text's code points against a limit and has none of its own. The package is
`ltr8-unicode-identifier` and the module is `ltr8.unicode_identifier`. Once it is released:

```
pip install ltr8-unicode-identifier
```

## A first look

```python
from ltr8.unicode_identifier import (
    IdentifierParser,
    IdentifierProfile,
    IdentifierSyntaxError,
    Unicode,
    normalize,
)

profile = IdentifierProfile(start_add="_", normalization="NFKC_CASEFOLD")
parser = IdentifierParser(profile)
parser.parse("Stra\u00dfe")  # 'strasse'
parser.try_parse("1abc")  # None
parser.is_valid("a b")  # False

refusal = parser.refusal("a-b")
refusal  # IdentifierSyntaxError('NOT_IDENTIFIER_CHARACTER', 1, False)
(refusal.rule, refusal.index, refusal.in_value)  # ('NOT_IDENTIFIER_CHARACTER', 1, False)

unicode = Unicode.of("17.0")
unicode.skeleton("p\u0430ypal")  # 'paypal'
unicode.confusable("p\u0430ypal", "paypal")  # True
unicode.restriction_level("p\u0430ypal")  # 'MINIMALLY_RESTRICTIVE'
normalize("NFD", "\u00e9")  # 'e\u0301'
```

## A tour by task

Each example is run by the tests, and its comment is the answer.

**Read an identifier.** A parser is made of a profile and two lengths, which count the value that
the profile's form makes, and reads a whole text, or a part of one by `pos` and `endpos` as
`re.Pattern.match` does. `parse` raises, `try_parse` answers `None`, `is_valid` a `bool`, and
`refusal` the error that `parse` would raise, or `None`. A text of more than 8,192 code points is a
limit, refused before anything else is asked of it.

```python
from ltr8.unicode_identifier import IdentifierConstraintError, IdentifierParser, IdentifierProfile

parser = IdentifierParser(IdentifierProfile(medial="-"))
parser.parse("--ab-c--", 2, 6)  # 'ab-c'
parser.refusal("ab-")  # IdentifierSyntaxError('MEDIAL_AT_END', 2, False)
short = IdentifierParser(IdentifierProfile(), max_length=4)
short.refusal("abcde")  # IdentifierConstraintError('MAX_LENGTH', 4)
one = IdentifierParser(IdentifierProfile(), max_length=1)
one.parse("e\u0301")  # '\xe9'
IdentifierParser(IdentifierProfile(), min_length=3).is_valid("ab")  # False
limit = parser.refusal("a" * 8193)
limit  # IdentifierLimitError('INPUT_LENGTH', 8192, 8192)
```

**Judge a text without a parser.** A profile finds the first fault of a text that is already the
value, and where the longest identifier from an index ends.

```python
from ltr8.unicode_identifier import IdentifierProfile

profile = IdentifierProfile(medial="-")
profile.violation("a--b")  # Violation(rule='MEDIAL_AFTER_MEDIAL', index=2, code_point='..')
profile.violation("a\u0301")  # Violation(rule='NOT_NORMALIZED', index=None, code_point=None)
profile.identifier_end("ab-c-", 0)  # 4
```

**Change a form.**

```python
from ltr8.unicode_identifier import is_normalized, normalize

normalize("NFKC_CASEFOLD", "A\u00ad\u00c5")  # 'a\xe5'
is_normalized("NFC", "e\u0301")  # False
```

**Compare names by skeleton.** A `ConfusableScope` keeps the first name of each skeleton and
answers the second.

```python
from ltr8.unicode_identifier import Unicode

unicode = Unicode.of("17.0")
scope = unicode.confusable_scope()
scope.add("paypal")  # None
scope.add("p\u0430ypal")  # Collision(first='paypal', second='p\u0430ypal')
scope.look_alike("p\u0430ypal")  # 'paypal'
len(scope)  # 1
unicode.first_collision(["a", "b", "\u0430"])  # Collision(first='a', second='\u0430')
```

**Restrict the scripts of a name.**

```python
from ltr8.unicode_identifier import Unicode

unicode = Unicode.of("17.0")
sorted(unicode.scripts("p\u0430ypal"))  # ['Cyrillic', 'Latin']
unicode.admits("SINGLE_SCRIPT", "p\u0430ypal")  # False
unicode.admits("SINGLE_SCRIPT", "p\u0430ypal", also=[["Latin", "Cyrillic"]])  # True
```

**Ask where a joiner may stand.**

```python
from ltr8.unicode_identifier import joiner_permitted

joiner_permitted("\u0628\u200c\u0628", 1)  # True
joiner_permitted("a\u200cb", 1)  # False
```

## The public surface

| Name | What it is |
|---|---|
| `IdentifierProfile` | The options of an identifier, and the judgement of a text by them |
| `IdentifierParser` | A profile with a least and a greatest length, which reads a text |
| `IdentifierSyntaxError`, `IdentifierConstraintError`, `IdentifierLimitError`, `IdentifierParserError` | The refusals of a parser: a text that is no identifier, a value of a length it declines, and a text over the input ceiling; and their base |
| `IncoherentProfileError`, `Violation` | A profile that cannot be made, and what is wrong with a text or a profile |
| `Unicode`, `ConfusableScope`, `Collision` | The version of UTS #39's tables, a scope of names, and two names of one skeleton |
| `normalize`, `is_normalized` | The seven forms |
| `is_xid_start`, `is_xid_continue`, `is_id_start`, `is_id_continue`, `is_default_ignorable`, `is_whitespace`, `is_pattern_whitespace`, `is_virama`, `joining_type`, `script_of`, `script_named` | The properties of one character |
| `joiner_permitted` | Whether a U+200C or U+200D stands where UTS #39 permits it |
| `restricts_scripts`, `restricts_characters` | What a restriction level asks |
| `UnicodeVersion`, `Normalization`, `Base`, `Rule`, `Constraint`, `Limit`, `JoiningType`, `RestrictionLevel`, `UNICODE_VERSIONS`, `RESTRICTION_LEVELS`, `ZWNJ`, `ZWJ` | The names and constants. A minor version may add a rule, a constraint or a limit; a caller that matches every one keeps a default arm |

The text is positional only. Every option is by keyword. A name of a type is a `Literal` of the
words the library takes, so a type checker catches a form that is spelled wrong.

## Rules a newcomer meets

- **A profile is of a base and additions.** `start_base` and `continue_base` are `XID`, `ID`,
  `ASCII` or `NONE`. `start_add`, `continue_add`, `medial` and `exclude` are sets of characters,
  given as a `str`. A medial character stands between two others and never starts or ends a name.
- **A profile that cannot be made is refused.** A profile with no Start character, a medial that is
  also a Start or Continue character, and an addition that cannot be seen are each
  `IncoherentProfileError`, a `ValueError` whose `violations` says why.
- **The value is what the form makes of the text.** `parse` answers it, and judges it, so
  `NFKC_CASEFOLD` makes `Stra\u00dfe` the identifier `strasse`.
- **A joiner is judged by its context.** U+200C and U+200D are Continue characters only where UTS
  #39 section 3.1.1.1 permits them, by the rules A1, A2 and B, each held to one script. A profile
  cannot add one, since it cannot be seen; the host's `XID_Continue` has them from Unicode 15.1.
- **A length is in code points**: a character is one whatever its octets, and so is a lone
  surrogate. `min_length` and `max_length` count the value that the form makes and not the text:
  `e` and U+0301 are two code points, `NFC` makes one of them, and a `max_length` of 1 admits them.
  A least is judged before a greatest, and both before the profile judges the value.
- **A text over 8,192 code points is a limit**, which no option moves: an `IdentifierLimitError`
  whose `limit` is `'INPUT_LENGTH'`, `bound` 8,192 and `index` that of the 8,193rd code point. It is
  counted on the text as it is given, before the form, and is judged before anything else of it,
  whatever the profile and the lengths are. A text of 8,191 soft hyphens and a letter is read under
  `NFKC_CASEFOLD`, and one of 8,192 is not.
- **A lone surrogate is refused before the form is applied**, as `NOT_START_CHARACTER` at the
  start and `NOT_IDENTIFIER_CHARACTER` after it, and so before the value's length is asked: it has
  no value. A `str` of Python may hold one.
- **An index is in code points.** Where the form changed the text, `in_value` is true and the index
  is into the value that the form made, counted from 0. A caller who wants the value asks
  `normalize(profile.normalization, text)`. Otherwise it is into the text passed, from its start and
  not from `pos`.
- **A refusal holds nothing of the text.** Its message, its `args`, its attributes, its pickle, and
  its `__context__` and `__cause__` hold a rule, an index, a flag, a limit or a bound, and no
  character. So the value of a text is not in it; see below.
- **A `str` subclass is read as the `str` it holds.** Its own methods are never called.
- **Two equal options are one parser.** A parser made of the same resolved options is equal to
  another and has the same `hash`, `repr` and pickle. A length at its default is a length not set.
- **A class that the library makes is not subclassed**, and a pickle of a value is remade by its
  constructor, which judges it again.

## Length limits

A parser has a greatest length by default, which a caller can raise to an upper bound of eight
times it. A length is in code points, and is the value's, after the profile's form.

| Type | Default | Upper bound |
|---|---|---|
| An identifier | 256 | 2,048 |

`IdentifierParser(profile, max_length=2048)` raises it. A value above the bound, and 0, is a
`ValueError`; an option that is no `int` is a `TypeError`. The default is the one `min_length`
is judged under: `min_length` is 0.

A text has one more limit that no option sets or moves, the input ceiling of 8,192 code points,
counted before the form. It is not a multiple of `max_length`: a parser of every `max_length`
refuses a text of 8,193 alike, as an `IdentifierLimitError`, and the receiver of one stores the name
another way or reads it with another reader. It guards the cost of the form: a text of 8,192 code
points is the longest that a parser puts in a form.

## Unicode versions

What turns on Unicode follows the host. The properties of a character, the four forms and
`str.isidentifier` are the interpreter's, and the interpreter carries a version of Unicode:

| Python | Unicode |
|---|---|
| 3.12 | 15.0 |
| 3.13 | 15.1 |
| 3.14 | 16.0 |
| 3.15 | 17.0 |

What UTS #39 gives a version of its own is asked of a `Unicode`: `Unicode.of("16.0")` forces a
version from 15.0 to 18.0, `Unicode.runtime()` is the host's, and `Unicode.latest()` is 18.0.
Forcing changes UTS #39's tables and the rules that read them, and nothing else. Only
`Unicode.runtime()` picks a version below the host's, where the host carries one that this library
does not, and it warns once, with a `RuntimeWarning`. The properties, the forms and the parser stay
the host's: they ask `unicodedata`, whatever it carries. Two hosts of different versions may part
on a character assigned between them.

On Python 3.12, U+200C and U+200D are no `XID_Continue`, so a text of one in a profile built on it
is refused as `NOT_IDENTIFIER_CHARACTER`, where a host of 15.1 or later reads it by its context. The
hub's `docs/differences.md` says so.

## Conformance

The tests run the hub's stated cases, `conformance/cases/` at the commit
`scripts/fetch-references.sh` pins: 1,859 cases of 15 files. On Python 3.12 the suite runs 1,486 and
skips 373: the 266 cases of `octets`, which a `str` has none of, and the 107 of `joiners`, which a
host of Unicode 15.0 reads otherwise. On 3.13, 3.14 and 3.15 it runs 1,593 and skips the 266. The 19
cases of the input ceiling that are of a text are run, and each is held to the limit's kind with its
figure and its index; the 6 of octets are skipped. The
tests also compare the tables with the hub's data files, which `scripts/generate_tables.py` reads to
write them, and CI fails if the tables are not what it writes.

## What a refusal holds

The hub's documents say that a refusal of a text whose form changed it carries the value. This port
holds nothing of the text, so that a message that a program logs cannot leak it. It gives `in_value`
in its place, and the caller asks `normalize` for the value. Whether a refusal should hold the
value, or any of the text, is the owner's to settle, and the hub's issues say how it stands.

## What it costs

`scripts/measure.py` tries 36 shapes of text at 256 and at 2,048 for each of 16 entry points, and
prints the dearest of each. The four parsers are given 256, 2,048 and 8,192 code points, the last
the input ceiling and up to 32,768 bytes of UTF-8, and the others as many bytes as the first two.
Memory is the same on every run, and the tests hold it to the ceilings below: the peak that a call
allocates, by `tracemalloc`, as a multiple of the text's bytes. Time is a clock's, so no test and no
CI step holds it. The script, run by hand, states it as a multiple of the time that the default
parser takes to read a text of `a` of the same length, and fails where a call takes more than three
times the ceiling, which is the slack for a busy machine. The dearest texts are U+FDFA under `NFKC`,
which is 18 characters each, a run of U+1D160 or of U+16127 under `NFC` (the dearest on 3.15), a
text of `a` and two blocks of marks, and a joiner among letters or marks. It tries marks of the
classes that sort, and the characters that compose backward: Hangul V and T, U+0B3E, U+0B47 with
U+0B3E, and U+0F81.

| Entry point | Time, at most | Memory, at most |
|---|---|---|
| normalize NFC | 4 | 10 |
| normalize NFD | 4 | 12 |
| normalize NFKC | 4 | 40 |
| normalize NFKD | 4 | 40 |
| normalize NFKC_CASEFOLD | 4 | 20 |
| parse, default | 12 | 10 |
| parse, NFKC_CASEFOLD | 12 | 20 |
| parse, NFKC | 12 | 40 |
| parse, ID and NFD | 16 | 12 |
| violation | 10 | 10 |
| identifier_end | 6 | 2 |
| skeleton | 24 | 28 |
| restriction_level | 2 | 24 |
| restricted_character | 4 | 4 |
| scripts | 2 | 16 |
| joiner_permitted | 6 | 10 |

The script also holds the growth of each shape with itself, from 256 to 2,048, to 24, where a
call that is linear grows 8, and of a parser's from 2,048 to 8,192, to 12, where a linear one
grows 4. At the ceiling the time is a multiple of four times what the default parser takes to read
2,048 characters of `a`, since a text of `a` of 8,192 is refused only after its form, for its
value's length, and that read is no measure of the cost.

On a host whose sort is quadratic the script allows more. A call that normalizes may take four
times the time ceiling at 8,192, and may grow to 32 from 2,048 to 8,192, where a linear host is held
to 12. The allowance is for the hosts that the README names, and a linear host is the regression
check: a parser that grows past 12 there has gained a cost of its own.

**The dearest text at the input ceiling depends on the host.** On a host whose sort is quadratic,
CPython 3.12.0, 3.13.0 and 3.14.0, it is a letter and 8,191 marks in descending runs of their
combining classes, or U+0F81 repeated, which is the dearer by a little: 64 to 66 ms under every
form that normalizes on 3.12.0. On a linear host, 3.15.3, the sort costs under half a millisecond
and the dearest texts are those that a form makes long: U+FDFA, which NFKC makes 18 times as long,
costs about 5 ms under `NFKC`, and U+16127 about 3 ms under `NFKC_CASEFOLD` and 2.6 ms under the
default `NFC`. `python scripts/measure.py --ceiling` times a parser of each form on the marks, over
24 classes (U+0315, class 232, U+0301, class 230, U+0316, class 220, and so on down) and over two
(U+0345 and then U+0316), on a text of one class, and on ASCII. These are milliseconds, the best of
50 reads, of a parser whose `max_length` is 2,048, on an arm64 Mac, on the two Pythons that CI runs
on, the oldest it admits and the newest:

| Text of 8,192 code points | Python | `NFC` | `NFD` | `NFKC` | `NFKD` | `NFKC_CASEFOLD` | `NONE` |
|---|---|---:|---:|---:|---:|---:|---:|
| a letter, marks of 24 classes, descending | 3.12.0 | 64.3 | 65.8 | 65.9 | 64.0 | 65.7 | 0.02 |
| | 3.15.3 | 0.35 | 0.09 | 0.35 | 0.09 | 0.47 | 0.03 |
| a letter, marks of 2 classes, descending | 3.12.0 | 32.2 | 33.4 | 32.8 | 31.8 | 33.4 | 0.02 |
| | 3.15.3 | 0.20 | 0.09 | 0.22 | 0.08 | 0.18 | 0.02 |
| a letter, marks of one class | 3.12.0 | 0.17 | 0.03 | 0.18 | 0.03 | 0.55 | 0.02 |
| | 3.15.3 | 0.16 | 0.03 | 0.16 | 0.03 | 0.25 | 0.02 |
| ASCII | 3.12.0 | 0.03 | 0.03 | 0.03 | 0.03 | 0.04 | 0.04 |
| | 3.15.3 | 0.05 | 0.05 | 0.05 | 0.05 | 0.06 | 0.05 |

On 3.12.0 the host's sort is quadratic, and the text costs 64 to 66 ms under every form that
normalizes. U+0F81 repeated costs 66 ms, the same, and is the dearest shape that the script found
there. The ceiling bounds it: a text four times as long costs about 16 times as much. On 3.15.3 the
host is linear, and the same text costs under half a millisecond. A parser with the form
`ASCII_CASEFOLD` or `NONE` never normalizes, and reads 8,192 characters in under 0.1 ms.

**On CPython 3.12.0, 3.13.0 and 3.14.0 the host's `unicodedata.normalize` is quadratic.** It is so
in a run of marks of different classes, which it puts in order, and in U+0F81. A text of `a` and two
runs of 1,023 marks, U+0345 and then U+0316, takes `normalize` to `NFD` 511 microseconds, about 2.3
times what the default parser takes to read 2,048 characters of `a`, and grows 60 to 87 times for 8
times the text. A run of marks of the four classes in turn (U+0345, U+0301, U+0316, U+0323) costs
about 0.7 of that, so two blocks are the dearer. It is every call that normalizes that suffers, and
not `normalize` to `NFC`, `NFD` and `NFKD` alone: `NFKC`, `NFKC_CASEFOLD`, `skeleton`, and each
parser whose form normalizes, the default `NFC` too. `skeleton` of two blocks takes 1.05 ms on
3.12.0 for one call, 4.8 times the default parser's read. The script times two calls, the host's
version and 15.0, which is 2.1 ms and 9.6 times. The CI's runner has taken 14 times, of two calls,
for the other pattern. Python 3.12.16, 3.13.18, 3.14.11 and 3.15.3 are linear. `normalize`,
`violation` and `is_normalized` have no limit of their own, and a caller who reads a long untrusted
text with them carries that cost: the input ceiling bounds a parser alone. The script finds such a
host by timing `unicodedata.normalize` alone, and allows the calls that normalize 128 times for 8
times the length there, and 24 times elsewhere.

A value that is kept holds no more than its size: a part of a larger text is copied once, and the
larger text is not kept. A `ConfusableScope` holds each name once with its skeleton.

## Building

```
python -m pip install --group dev
scripts/fetch-references.sh
ruff check && ruff format --check && mypy
python scripts/generate_tables.py --check
pytest
python scripts/measure.py --memory
```

The tests and CI hold memory alone, which is the same on every run. `python scripts/measure.py`,
run by hand, holds time as well, and a clock decides nothing else.

`scripts/fetch-references.sh` takes the hub's data and cases at its pinned commit into
`.references/`, which is not committed. `scripts/generate_tables.py` writes the tables of the
library from the data, and `--check` fails where they are not what it writes.

## Issues and contributions

This is a port of ltr8-unicode-identifier, whose hub is
[ltr8-io/ltr8-unicode-identifier](https://github.com/ltr8-io/ltr8-unicode-identifier). Every port at
the same `MAJOR.MINOR` has the same surface and gives the same answers; the patch is each port's
own. The documentation is at https://ltr8.io.

Report a problem at the hub's issues. This repository's issues are off, and its pull requests are
not accepted: a change starts from an issue at the hub, so that every port agrees on it. The hub's
[`CONTRIBUTING.md`](https://github.com/ltr8-io/ltr8-unicode-identifier/blob/main/CONTRIBUTING.md)
says how.

## Origin

Written from the hub's documents, its data and its stated cases, as the first implementation of
this library in Python. No other port was read before its answers passed the suite.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](LICENSE).

The tables are made from the Unicode Consortium's data files, under the Unicode License V3, which
is in [`LICENSE-unicode.txt`](LICENSE-unicode.txt).
