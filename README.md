# ltr8-unicode-identifier-python

Unicode identifiers and their security for Python: the profiles of UAX #31 and a format of them, the
normalization forms of UAX #15 with `NFKC_Casefold`, and the skeletons, confusables and restriction
levels of UTS #39.

It is the Python port of the ltr8-unicode-identifier project, one library in several languages,
whose hub is [ltr8-io/ltr8-unicode-identifier](https://github.com/ltr8-io/ltr8-unicode-identifier).
The documentation of the ltr8 libraries is published at https://ltr8.io.

It is a library of identifiers, and not of names for any one language's grammar: a profile says
which characters start an identifier, which continue it, which stand only between two others, and
what form a value is made in. It is not a lexer, and it does not decide what a program does with
two names that look alike. It reads a `str`, and its one dependency is of the same family.

## Requirements

Python 3.12 or later, and one dependency,
[ltr8-unicode-units](https://github.com/ltr8-io/ltr8-unicode-units-python), 1.0 and below 2, which
counts a text's code points against a limit and has none of its own. The package is
`ltr8-unicode-identifier` and the module is `ltr8.unicode_identifier`:

```
pip install ltr8-unicode-identifier
```

## A first look

```python
from ltr8.unicode_identifier import (
    IdentifierFormat,
    IdentifierProfile,
    IdentifierSyntaxError,
    Unicode,
    normalize,
)

IdentifierFormat.STANDARD.read("caf\u00e9")  # 'caf\xe9'
profile = IdentifierProfile(start_add="_", normalization="NFKC_CASEFOLD")
fmt = IdentifierFormat(profile=profile)
fmt.read("Stra\u00dfe")  # 'strasse'
fmt.read_str("Stra\u00dfe")  # 'Stra\xdfe'
fmt.try_read("1abc")  # None
fmt.is_valid("a b")  # False
fmt.write("_x")  # '_x'

try:
    fmt.read("a-b")
except IdentifierSyntaxError as refusal:
    refusal  # IdentifierSyntaxError('NOT_IDENTIFIER_CHARACTER', 1)
    (refusal.rule, refusal.index)  # ('NOT_IDENTIFIER_CHARACTER', 1)

unicode = Unicode.of("17.0")
unicode.skeleton("p\u0430ypal")  # 'paypal'
unicode.confusable("p\u0430ypal", "paypal")  # True
unicode.restriction_level("p\u0430ypal")  # 'MINIMALLY_RESTRICTIVE'
normalize("NFD", "\u00e9")  # 'e\u0301'
```

## A tour by task

Each example is run by the tests, and its comment is the answer.

**Read an identifier.** A format is made of a profile and two lengths, which count the value that
the profile's form makes, and reads a whole text, or a part of one by `pos` and `endpos` as
`re.Pattern.match` does. `read` answers the identifier and raises a refusal,
`try_read` answers `None` in place of one, and `is_valid` a `bool`; neither of those
raises, nor calls a refusal. A text of more than 8,192 code points, and a text with more than 30
marks in a row, are limits, refused before the form is applied.

```python
from ltr8.unicode_identifier import IdentifierFormat, IdentifierParserError, IdentifierProfile


def refusal(fmt, text):
    try:
        fmt.read(text)
    except IdentifierParserError as error:
        return error


fmt = IdentifierFormat(profile=IdentifierProfile(medial="-"))
fmt.read("--ab-c--", 2, 6)  # 'ab-c'
refusal(fmt, "ab-")  # IdentifierSyntaxError('MEDIAL_AT_END', 2)
short = IdentifierFormat(max_length=4)
refusal(short, "abcde")  # IdentifierConstraintError('MAX_LENGTH', 4, 5)
one = IdentifierFormat(max_length=1)
one.read("e\u0301")  # '\xe9'
IdentifierFormat(min_length=3).is_valid("ab")  # False
refusal(fmt, "a" * 8193)  # IdentifierLimitError('INPUT_LENGTH', 8192, 8192)
refusal(fmt, "q" + "\u0301" * 31)  # IdentifierLimitError('MARKS_IN_A_ROW', 30, 1)
```

**Read a value of one's own.** `read_value` hands a function of the caller's the text, the range
read and the identifier, once the text is read, and answers what it makes. It is called for no text
refused, and may not answer `None`.

```python
from ltr8.unicode_identifier import IdentifierFormat

fmt = IdentifierFormat.STANDARD
fmt.read_value("x=abc;", lambda text, pos, endpos, name: (pos, endpos, name), 2, 5)  # (2, 5, 'abc')
fmt.try_read_value("x=1bc;", lambda text, pos, endpos, name: name, 2, 5)  # None
```

**Write an identifier.** `write` answers the text as it is given, where `read_str` reads it, and
refuses it where that read refuses it, with the same error. An identifier is a `str` and has no
parts, so it is the one write. `is_writable` answers whether `write` would write a text, or the
range of one that `pos` and `endpos` give, as `is_valid` does.

```python
from ltr8.unicode_identifier import IdentifierFormat

fmt = IdentifierFormat.STANDARD
fmt.write("abc")  # 'abc'
fmt.is_writable("1abc")  # False
fmt.is_writable("x=abc;", 2, 5)  # True
```

**The one identifier a read answers and a write refuses.** More than 30 marks in a row is a limit,
counted in the text as it is written. A form can lengthen a run of marks, so the identifier that a
read answers can hold a run that a write of it refuses, as `MARKS_IN_A_ROW`. Only an identifier
whose run of marks its form lengthened past 30 is refused so; every other identifier is written as
itself and reads again as itself. This is the owner's choice of 2026-12-16, over judging the run a
second time on the value (the hub's `docs/answers.md`, Marks in a row). The text as given is always
written: `write` of a text that a read reads never refuses it. Under `NFC` one such text is U+FB2D
and 15 of U+0FB9, 16 code points with 15 marks in a row, whose identifier is 33 code points with 32
marks in a row:

```python
from ltr8.unicode_identifier import IdentifierFormat

fmt = IdentifierFormat.STANDARD
text = "\ufb2d" + "\u0fb9" * 15
value = fmt.read(text)
len(value)  # 33
fmt.write(text) == text  # True
fmt.is_writable(value)  # False
```

**Refuse in one's own way.** A format is given a refusal of the caller's for its reads, and one
for its writes: any object with the three methods, each answering the exception to raise. A read's
methods are handed the very text the read was given and its range, then the format, then why.

```python
from ltr8.unicode_identifier import IdentifierFormat


class Refusal:
    def syntax(self, text, pos, endpos, fmt, rule, index, value, value_index):
        return KeyError(f"{rule} at {index}")

    def length(self, text, pos, endpos, fmt, constraint, count, bound):
        return KeyError(f"{count} code points, over {bound}")

    def limit(self, text, pos, endpos, fmt, limit, bound, index):
        return KeyError(f"{limit} at {index}")


mine = IdentifierFormat(max_length=3, read_refusal=Refusal())
try:
    mine.read("abcd")
except KeyError as error:
    error.args  # ('4 code points, over 3',)
```

**Judge a text without a format.** A profile finds the first fault of a text that is already the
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
| `IdentifierFormat` | A profile with a least and a greatest length, and the caller's refusals, which reads a text and writes one: `IdentifierFormat(*, profile=None, min_length=None, max_length=None, read_refusal=None, write_refusal=None)`, and `IdentifierFormat.STANDARD`, the format of none |
| `fmt.profile`, `fmt.min_length`, `fmt.max_length` | What holds in a format, the defaults included |
| `fmt.read(text, /, pos=0, endpos=sys.maxsize)`, `fmt.read_str`, `fmt.read_value(text, value, /, pos, endpos)` | The identifier, a `str`; the text as given; and what the caller's value function makes |
| `fmt.try_read`, `fmt.try_read_str`, `fmt.try_read_value`, `fmt.is_valid` | The same, with `None` in place of a refusal, and whether a read reads |
| `fmt.write(text, /)`, `fmt.is_writable(text, /, pos=0, endpos=sys.maxsize)` | The text as given, where it reads, and whether it, or a range of it, does |
| `IdentifierValue` | The shape of a value function: `(text, pos, endpos, identifier, /) -> T` |
| `IdentifierFormat.ReadRefusal`, `IdentifierFormat.WriteRefusal`, `DEFAULT_READ_REFUSAL`, `DEFAULT_WRITE_REFUSAL` | The methods a refusal of the caller's has, and the library's own |
| `IdentifierSyntaxError`, `IdentifierConstraintError`, `IdentifierLimitError`, `IdentifierParserError` | The library's refusals: a text that is no identifier, a value of a length it declines, and a text over a limit: the input ceiling or marks in a row; and their base |
| `IncoherentProfileError`, `Violation` | A profile that cannot be made, and what is wrong with a text or a profile |
| `Unicode`, `ConfusableScope`, `Collision` | The version of UTS #39's tables, a scope of names, and two names of one skeleton |
| `normalize`, `is_normalized` | The seven forms |
| `is_xid_start`, `is_xid_continue`, `is_id_start`, `is_id_continue`, `is_default_ignorable`, `is_whitespace`, `is_pattern_whitespace`, `is_virama`, `joining_type`, `script_of`, `script_named` | The properties of one character |
| `joiner_permitted` | Whether a U+200C or U+200D stands where UTS #39 permits it |
| `restricts_scripts`, `restricts_characters` | What a restriction level asks |
| `UnicodeVersion`, `Normalization`, `Base`, `Rule`, `Constraint`, `Limit`, `JoiningType`, `RestrictionLevel`, `UNICODE_VERSIONS`, `RESTRICTION_LEVELS`, `ZWNJ`, `ZWJ` | The names and constants. A minor version may add a rule, a constraint or a limit; a caller that matches every one keeps a default arm |

The text is positional only. Every option is by keyword. A name of a type is a `Literal` of the
words the library takes, so a type checker catches a form that is spelled wrong.

## Moving from 1.1

The parser is gone, and a format takes its place. Each call of 1.1 and the one that replaces it:

| 1.1 | Now |
|---|---|
| `IdentifierParser(profile, min_length=..., max_length=...)` | `IdentifierFormat(profile=profile, min_length=..., max_length=...)` |
| `parser.profile`, `parser.min_length`, `parser.max_length` | `fmt.profile`, `fmt.min_length`, `fmt.max_length` |
| `parser.parse(text, pos, endpos)` | `fmt.read(text, pos, endpos)` |
| `parser.try_parse(text, pos, endpos)` | `fmt.try_read(text, pos, endpos)` |
| `parser.is_valid(text, pos, endpos)` | `fmt.is_valid(text, pos, endpos)` |
| `parser.refusal(text, pos, endpos)` | `fmt.read` in a `try`, which raises the same error; or a refusal of the caller's own |
| `constraint, bound = error.args`, of an `IdentifierConstraintError` | `constraint, bound, count = error.args`, or `error.constraint` and `error.bound`: `args` hold three |

A format reads every text a parser of the same options read, to the same identifier, and refuses
every other with the same error. An `IdentifierConstraintError` holds the count beside them, the
third of its `args`, which held two in 1.1: that is a break for a caller that unpacked them.

## Rules a newcomer meets

- **A profile is of a base and additions.** `start_base` and `continue_base` are `XID`, `ID`,
  `ASCII` or `NONE`. `start_add`, `continue_add`, `medial` and `exclude` are sets of characters,
  given as a `str`. A medial character stands between two others and never starts or ends a name.
- **A profile that cannot be made is refused.** A profile with no Start character, a medial that is
  also a Start or Continue character, and an addition that cannot be seen are each
  `IncoherentProfileError`, a `ValueError` whose `violations` says why.
- **The value is what the form makes of the text.** `read` answers it, and judges it, so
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
- **More than 30 marks in a row is a limit**, which no option moves: an `IdentifierLimitError`
  whose `limit` is `'MARKS_IN_A_ROW'`, `bound` 30 and `index` that of the run's first mark. The
  count is of the text as it is written, before the form, and it holds under every form, `NONE` and
  `ASCII_CASEFOLD` among them. A mark is a character of `General_Category` `Mn`, `Mc` or `Me` of
  the host's Unicode, or U+FF9E or U+FF9F; a `Default_Ignorable_Code_Point` that is no mark
  neither counts nor ends a run; anything else ends it. It is judged after the input ceiling and a
  lone surrogate, and before the form, the value's length and the profile. 30 is the figure of UAX
  #15's Stream-Safe Text Format, but the count is not UAX #15's: it counts marks by category in the
  text as written, where the standard counts the non-starters of its NFKD, so U+0344 is one mark
  here and two there, and the library refuses what the standard would cut. It bounds what a form's
  reordering costs.
- **A lone surrogate is refused before the form is applied**, as `NOT_START_CHARACTER` at the
  start and `NOT_IDENTIFIER_CHARACTER` after it, and so before the value's length is asked: it has
  no value. A `str` of Python may hold one.
- **An index is in code points, and into the text passed.** It is counted from the start of the
  text and not from `pos`, and never into the value that the form made. Where the form changed the
  text, it is the start of the character written whose form holds the character refused: a run
  that the form composes or reorders as one, `e` and U+0301 under `NFC`, is answered by its start,
  and a character that the form deletes is passed over, to the next. A lone surrogate, a limit and
  an empty value are refused at their own place, and an empty value at the start of the part read.
  A caller who wants the value asks `normalize(profile.normalization, text)`, and the index into
  it of `profile.violation(value)`.
- **A refusal holds nothing of the text.** Its message, its `args`, its attributes, its pickle, and
  its `__context__` and `__cause__` hold a rule, an index, a limit or a bound, a count of a
  length, and no character. An `IdentifierConstraintError` holds the `bound` and the `count`, the
  code points of the value held to it. So the value of a text is not in it; see below.
- **A `str` subclass is read as the `str` it holds.** None of its methods is called by a read, a
  write or a check, and its type is asked of `type`, not of `isinstance`. A name given as an option,
  a form or a base among them, is made the plain `str` it holds before it is judged, so that no
  `__eq__`, `__hash__` or `__str__` of a subclass is called.
- **Two equal options are one format.** A format made of the same resolved options and the same
  refusals is equal to another and has the same `hash`, `repr` and pickle. A length at its default
  is a length not set, and so is the profile `IdentifierProfile()`.
- **Two reads answer a `str`.** `read` answers the identifier, which is kept and
  compared, and `read_str` the text as given; a caller that binds a field of type `str` binds
  `read`, and asks for `read_str` by name. `write` writes what `read_str` reads.
- **A refusal of the caller's answers the exception**, which the format raises outside any `except`
  block. A read's `syntax` is handed, beside the rule and the index, the value the form made and the
  index in it, where the form changed the range, and `None` for both where it did not. A write's
  `length` is handed no text. The library's own refusal ignores the text it is handed.
- **No read takes octets.** A `bytes` is a `TypeError`: decode it first.
- **A class that the library makes is not subclassed**, and a pickle of a value is remade by its
  constructor, which judges it again.

## Length limits

A format has a greatest length by default, which a caller can raise to an upper bound of eight
times it. A length is in code points, and is the value's, after the profile's form.

| Type | Default | Upper bound |
|---|---|---|
| An identifier | 256 | 2,048 |

`IdentifierFormat(profile=profile, max_length=2048)` raises it. A value above the bound, and 0, is a
`ValueError`; an option that is no `int` is a `TypeError`. The default is the one `min_length`
is judged under: `min_length` is 0.

A text has two more limits that no option sets or moves. One is the input ceiling of 8,192 code
points, counted before the form. It is not a multiple of `max_length`: a format of every
`max_length` refuses a text of 8,193 alike, as an `IdentifierLimitError`, and the receiver of one
stores the name another way or reads it with another reader. It guards the cost of the form: a text
of 8,192 code points is the longest that a format puts in a form. The other is 30 marks in a row,
which guards what the form's reordering costs: no run that a form puts in order is of more than 63
non-starters, 62 under `NFKC_CASEFOLD`. A text refused for either is refused under every form.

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
does not, and it warns once, with a `RuntimeWarning`. The properties, the forms and the format stay
the host's: they ask `unicodedata`, whatever it carries. Two hosts of different versions may part
on a character assigned between them.

On Python 3.12, U+200C and U+200D are no `XID_Continue`, so a text of one in a profile built on it
is refused as `NOT_IDENTIFIER_CHARACTER`, where a host of 15.1 or later reads it by its context. The
hub's `docs/differences.md` says so.

## Conformance

The tests read the project's conformance suite at the hub commit that `scripts/fetch-references.sh`
pins: 2,478 cases of 17 files, written to version 3 of the case format. On Python 3.12 the suite
runs 2,071 and skips 407: the 296 cases of `octets`, which a `str` has none of, and the 111 of
`joiners`, which a host of Unicode 15.0 reads otherwise. On 3.13, 3.14 and 3.15 it runs 2,182 and
skips the 296. The 25 cases of the input ceiling that are of a text are run, and so are the 198 of
marks in a row, but the 2 of them that hold a joiner on 3.12; each is held to its limit's kind with
its figure and its index, and the 7 of octets are skipped. The 55 cases of a lone surrogate are run,
which a `str` holds. Every refusal for a length is held to its count and its bound, the 68 that
state a count among them, and each of the 44 values that such a text has is read again and written
again, and refused for the case's length with the case's count.

Each case is asked of the format of no option, of `IdentifierFormat.STANDARD` where the case sets
none, and of one made with the case's options, the library's refusals or a caller's: through every
read, to the identifier, to the text as given and to a value of the caller's, of the read that
answers `None`, of `is_valid`, of `is_writable`, of a range of a larger text, and of the write of
the text as given. A refusal is compared exactly, its kind, its rule or constraint, its index, its
count and its bound, and holds nothing of the caller's text or of its surroundings in a range. A
wrong answer planted in a copy of the cases, or in the library's answers, fails the suite. The
suite's reader is `tests/hub/`, the same bytes in every Python port, and `tests/hub_adapter.py` is
this port's adapter of it.

The tests also compare the tables with the hub's data files, which `scripts/generate_tables.py`
reads to write them, and CI fails if the tables are not what it writes.

## What a refusal holds

A refusal holds a rule and an index into the text that the caller passed, and nothing else. The
hub's documents say the same, and every port follows them. The value that the form made of a text
is not in it, and nor is any character of the text, so that a message that a program logs cannot
leak it. A caller who wants the value asks `normalize` of the profile's form.

The index is found by a bisection over the code point boundaries of the text, by the length of each
prefix's form, so that a text of n code points puts O(log n) prefixes in the form and not n. A text
of 8,192 code points that the form shortens to a few, refused under `NFKC_CASEFOLD` with a
`max_length` of 2,048, puts 14 in it. That is all the cost of an index beyond the read.

## What it costs

`scripts/measure.py` tries 37 shapes of text at 256 and at 2,048 for each of 16 entry points, and
prints the dearest of each. The four formats are given 256, 2,048 and 8,192 code points, the last
the input ceiling and up to 32,768 bytes of UTF-8, and the others as many bytes as the first two.
Memory is the same on every run, and the tests hold it to the ceilings below: the peak that a call
allocates, by `tracemalloc`, as a multiple of the text's bytes. Time is a clock's, so no test and no
CI step holds it. The script, run by hand, states it as a multiple of the time that the default
format takes to read a text of `a` of the same length, and fails where a call takes more than three
times the ceiling, which is the slack for a busy machine. The dearest texts are U+FDFA under `NFKC`,
which is 18 characters each, a run of U+1D160 under `NFC`, U+1F82 under `NFKC_CASEFOLD`, and, for a
call that has no limit on marks, a text of `a` and two blocks of marks. It tries marks of the
classes that sort, a letter and 30 marks, the characters that compose backward (Hangul V and T,
U+0B3E, U+0B47 with U+0B3E, U+0F81), and a joiner among letters or marks.

| Entry point | Time, at most | Memory, at most |
|---|---|---|
| normalize NFC | 4 | 10 |
| normalize NFD | 4 | 12 |
| normalize NFKC | 4 | 40 |
| normalize NFKD | 4 | 40 |
| normalize NFKC_CASEFOLD | 4 | 20 |
| is_valid, default | 12 | 10 |
| is_valid, NFKC_CASEFOLD | 12 | 20 |
| is_valid, NFKC | 12 | 40 |
| is_valid, ID and NFD | 16 | 12 |
| violation | 10 | 10 |
| identifier_end | 6 | 2 |
| skeleton | 24 | 28 |
| restriction_level | 2 | 24 |
| restricted_character | 4 | 4 |
| scripts | 2 | 16 |
| joiner_permitted | 6 | 10 |

The script also holds the growth of each shape with itself, from 256 to 2,048, to 24, where a
call that is linear grows 8, and of a format's from 2,048 to 8,192, to 12, where a linear one
grows 4. At the ceiling the time is a multiple of what the default format takes to read 2,048
characters of `a`, taken four times, since a text of `a` of 8,192 is refused only after its form,
for its value's length, and that read is no measure of the cost.

On a host whose sort is quadratic the script allows the calls that have no limit on marks more:
`normalize` and `skeleton` may grow to 128 from 256 to 2,048, where a linear host is held to 24. A
format has no such allowance. It refuses more than 30 marks in a row before any form, so it is
held to linear on every host, and a format that grows past 24 on one has gained a cost of its own.

**The dearest text at the input ceiling is U+FDFA under `NFKC`, on every host.** It is 6.5 to 6.7 ms
on 3.12.0 and on 3.15.3. The host's sort used to decide it: on CPython 3.12.0, 3.13.0 and 3.14.0 a
letter and 8,191 marks in descending runs of their combining classes cost 64 to 66 ms under every
form that normalizes, and U+0F81 repeated the same. A text with more than 30 marks in a row is
refused now, before the form, in 0.02 ms, and no sort is of more than 63 non-starters in a row (62
under `NFKC_CASEFOLD`), which U+1F82 followed by 30 of U+0344 reaches. That text, repeated to 8,192
code points with each group separated by the starter U+1F82 so that no run passes 30, costs 1.2 ms
under `NFC` on 3.12.0, and 2.2 ms under `NFKC_CASEFOLD`, the dearest form for it. U+1D160, a symbol
whose decomposition is a starter and two marks, costs 4.1 ms under `NFC` and `NFKC`, which compose
it again. `python scripts/measure.py --ceiling` times a format of each form on these texts. These
are milliseconds, the best of 50 checks by `is_valid`, of a format whose `max_length` is 2,048, on
an arm64 Mac, on the two Pythons that CI runs on, the oldest it admits and the newest:

| Text of 8,192 code points | Python | `NFC` | `NFD` | `NFKC` | `NFKD` | `NFKC_CASEFOLD` | `NONE` |
|---|---|---:|---:|---:|---:|---:|---:|
| U+FDFA, repeated | 3.12.0 | 1.81 | 1.80 | 6.68 | 2.30 | 2.16 | 1.76 |
| | 3.15.3 | 1.75 | 1.75 | 6.53 | 2.42 | 2.19 | 1.73 |
| U+1D160, repeated | 3.12.0 | 4.13 | 1.93 | 4.16 | 1.97 | 3.07 | 1.73 |
| | 3.15.3 | 4.08 | 1.87 | 4.03 | 1.83 | 2.10 | 1.68 |
| U+1F82, then 30 of U+0344, repeated | 3.12.0 | 1.22 | 0.95 | 1.22 | 0.93 | 2.16 | 0.87 |
| | 3.15.3 | 1.24 | 0.97 | 1.22 | 1.00 | 1.48 | 0.79 |
| a letter, marks of 24 classes, descending, refused | 3.12.0 | 0.02 | 0.02 | 0.02 | 0.02 | 0.02 | 0.02 |
| | 3.15.3 | 0.02 | 0.02 | 0.02 | 0.02 | 0.02 | 0.02 |
| ASCII | 3.12.0 | 0.03 | 0.03 | 0.03 | 0.03 | 0.04 | 0.03 |
| | 3.15.3 | 0.04 | 0.04 | 0.04 | 0.04 | 0.05 | 0.04 |

The refusal of the 24 classes costs nothing, whatever the host. The scan for a run is one pass over
the text, in code points: under `NONE`, which reads no form, it is the whole cost of a text of 8,192
code points with a character above U+0300, 0.8 to 1.8 ms, and a text of ASCII is passed over in
no time. A format with the form `ASCII_CASEFOLD` or `NONE` never normalizes.

**On CPython 3.12.0, 3.13.0 and 3.14.0 the host's `unicodedata.normalize` is quadratic.** It is so
in a run of marks of different classes, which it puts in order, and in U+0F81. A text of `a` and two
runs of 1,023 marks, U+0345 and then U+0316, takes `normalize` to `NFD` 511 microseconds, about 2.3
times what the default format takes to read 2,048 characters of `a`, and grows 60 to 87 times for 8
times the text. A run of marks of the four classes in turn (U+0345, U+0301, U+0316, U+0323) costs
about 0.7 of that, so two blocks are the dearer. A format is spared: it refuses more than 30 marks
in a row before it asks a form, so the host's sort is never over more than 63. `normalize`,
`skeleton`, `violation` and `is_normalized` have no limit on marks, and a caller who reads a long
untrusted text with them carries that cost: `skeleton` of two blocks takes 1.05 ms on 3.12.0 for
one call, 4.8 times the default format's read, and the script times two calls, the host's version
and 15.0, which is 2.1 ms and 9.6 times. The CI's runner has taken 14 times, of two calls, for the
other pattern. Python 3.12.16, 3.13.18, 3.14.11 and 3.15.3 are linear. The script finds such a host
by timing `unicodedata.normalize` alone, and allows `normalize` and `skeleton` 128 times for 8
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

`scripts/fetch-references.sh` takes the hub's data and its conformance suite at the commit its
`HUB_PIN` names into `.suite/`, which is not committed. `scripts/generate_tables.py` writes the
tables of the library from the data, and `--check` fails where they are not what it writes.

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

Written from the hub's documents, its data and its stated cases, and from UAX #31, UAX #15 and
UTS #39, as the first implementation of this library in Python.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](LICENSE).

The tables are made from the Unicode Consortium's data files, under the Unicode License V3, which
is in [`LICENSE-unicode.txt`](LICENSE-unicode.txt).
