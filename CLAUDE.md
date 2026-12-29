# ltr8-unicode-identifier — UAX #31, UAX #15 and UTS #39

A Python library, `ltr8.unicode_identifier`. It depends on `ltr8-unicode-units` alone
(Conventions). Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_profile.py` | `IdentifierProfile`, `Violation`, `IncoherentProfileError`, and the judgement of a text by a profile |
| `_read.py` | The read: the order it judges in, the range `pos` and `endpos` give, and the fault it answers, which holds no text |
| `_format.py` | `IdentifierFormat`, `IdentifierValue`: the options, the reads and the write, the caller's refusals and the library's own |
| `_written.py` | Where, in a text the form changed, the character written starts whose form holds the one refused: the Java's `WrittenIndex`, bisected, SHRINK 4 |
| `_errors.py` | `IdentifierSyntaxError`, `IdentifierConstraintError` and `IdentifierLimitError`, whose messages hold numbers and words of the library's alone |
| `_unicode.py` | `Unicode`, `ConfusableScope`, `Collision`: UTS #39's skeletons, confusables, scripts and restriction levels, of a version |
| `_joiners.py` | Where a U+200C or U+200D may stand, UTS #39 section 3.1.1.1 |
| `_forms.py` | The seven forms; `NFKC_CASEFOLD` is a translate table over the host's `NFD` and `NFC` |
| `_host.py`, `_properties.py` | The properties of a character, by the host's `str.isidentifier` and `unicodedata`, and by tables where the host has none |
| `_ucd.py`, `_data_<version>.py` | Tables, written by `scripts/generate_tables.py` from the hub's data: never by hand |
| `_ranges.py`, `_text.py`, `_types.py` | Range tables, the plain `str` and `int` of a caller's, and the `Literal` names |

**The host answers what it can.** XID is `str.isidentifier`, ID is `unicodedata.category` and
Other_ID_Start and Other_ID_Continue, the four forms are `unicodedata.normalize`, a script and a
joining type come from tables of 18.0 for the characters the host assigns. UTS #39's tables are of
a version a caller names, 15.0 to 18.0. No Unicode version is fixed: the host's moves with Python
(README, Unicode versions).

`README.md` is the account a consumer reads. Outstanding work is the hub's issues, and this
repository keeps no list of its own.

This repository is the Python port of the ltr8-unicode-identifier project, one library in several
languages, managed from its hub, `../ltr8-unicode-identifier`
([ltr8-io/ltr8-unicode-identifier](https://github.com/ltr8-io/ltr8-unicode-identifier)), whose
`CLAUDE.md` describes the flow across repositories. The hub holds what every port shares: the
issues, `conformance/cases/`, `docs/surface.md`, `docs/differences.md` and the data under `ucd/`.
This port lacks `octets`, which a `str` has none of, and on a host of Unicode 15.0 (Python 3.12)
`joiners`.

Three of the project's rules bear on every change here:

- **No port is the reference.** UAX #31, UAX #15, UTS #39 and the hub's contract are.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-unicode-identifier#N` and never close. Issues are off in this repository, and
  third parties cannot open pull requests here (`CONTRIBUTING.md`).
- **The ports agree on `MAJOR.MINOR`, and the patch is this port's own.** A minor or major
  version is released in every port together, on the owner's word, and this port with nothing to
  change still releases the number. A patch is this port's alone: a fix to a defect against the
  suite, to the cost or to the build, or packaging Python alone needs. It changes no surface and
  no answer the suite asks for, and moves no other port's number. A prerelease is this port's own
  and claims no alignment. `pyproject.toml` holds the next development version, `1.1.1.dev0`, and
  no `Private :: Do Not Upload` classifier.

## Provenance

Written from the hub's documents, `conformance/cases/` and `ucd/` at the commit
`scripts/fetch-references.sh` pins, from UAX #31, UAX #15 and UTS #39 as unicode.org serves them,
and from no other port's code. The Java, TypeScript, Rust and Go ports were not read before the
answers passed the suite. After they passed, the hub's comparison (`conformance/run.sh`) was run
with the Java and the TypeScript on hosts of 15.0 and 17.0, and with the Java alone on 15.1 and
16.0. The tests that are not the suite's are this port's own.

## Build

This list is the CI job, in order:

```
python -m pip install --upgrade pip
python -m pip install --group dev
ruff check
ruff format --check
mypy
scripts/fetch-references.sh
python scripts/generate_tables.py --check
pytest
python scripts/measure.py --memory
python -m build
twine check --strict dist/*
PYTHON=python scripts/smoke.sh
```

CI has two jobs, `Python 3.12` (3.12.0, `ubuntu-24.04`) and `Python 3.15` (`ubuntu-26.04`). The
tests that depend on the host's Unicode version are written so that each passes on every Python
from 3.12 to 3.15, and a test holds the host's version to the table in the README.

- `scripts/fetch-references.sh` takes the hub's `ucd/` and `conformance/` at the commit `HUB_PIN`
  names into `.suite/`, from the sibling checkout `../ltr8-unicode-identifier` where that holds the
  commit, and otherwise from GitHub, with no token. A suite that is not fetched, or is of another
  commit, fails the tests and is never skipped. `HUB_PIN` is the port's one pin: the line the hub's
  `scripts/check-ucd.sh` reads, as its `docs/adding-a-port.md` asks, and the line
  `tests/hub_adapter.py` reads the pin from. No other file states it.
- `LTR8_HUB_UNICODE_IDENTIFIER` names another directory of the hub's suite to read the cases of. A
  git checkout of the hub is held by its own commit: its `HEAD` must be the commit `HUB_PIN` names
  in `scripts/fetch-references.sh`, nothing under its `conformance/` may differ from that commit,
  each file compared with the commit's blob so that no index flag or ignore hides a change, and a
  `PIN` in it is not read. Any other directory is held by its `PIN`, as `.suite/` is. To try a
  change to the suite before the pin moves, commit it in a clone of the hub, set `HUB_PIN` to that
  commit in the working tree alone, uncommitted, and name the clone. With it, the hub's
  `ltr8cases.py plant` shows that the reader finds a fault: give `--out` a directory
  `conformance/cases` within one that holds a `PIN` of the pin, and name that directory.

The tests and CI hold memory alone (`scripts/measure.py --memory`): no clock decides a test.
`python scripts/measure.py`, run by hand, holds time too.

## Releasing

A published version is permanent. The owner agrees that a version is ready, and releases it:

1. A change sets `version` in `pyproject.toml`, drops the classifier `Private :: Do Not Upload`,
   gives `CHANGELOG.md` the version and its day, and the README the version released in place of
   "Nothing is released". `Homepage` is the port's page, `https://ltr8.io/unicode-identifier/python/`,
   and is already set.
2. CI is green for the commit on `main` that states it, matched by SHA. That commit is tagged
   `v<version>`, on the owner's word for that version.
3. `release.yml` refuses a tag that is not `v` and the version, or whose commit is not on `main`,
   runs the steps above on Python 3.12, and waits at the `pypi` environment for the owner.
4. The owner approves the environment, and the upload by trusted publishing follows. The first
   version needs a pending trusted publisher on PyPI: owner `ltr8-io`, this repository, the
   workflow `release.yml` and the environment `pypi`, which the owner sets.

No version is set, in any file, before the owner has agreed.

## Conventions

- Python 3.12 and later. `ruff` at 100 columns, `mypy --strict` over `src` and `tests`.
- A comment says why, and not what. A behaviour is pinned by an exact test.
- No literal control character, and no non-ASCII character in a test: write `é`.
- No `from __future__ import annotations`: the hints are read at run time.
- One runtime dependency, `ltr8-unicode-units` 1.0 and below 2, of the ltr8 family, which counts a
  format's length in code points. Only `_read.py` imports it, and nothing else outside the
  standard library is imported (`test_costs.py`). The dev group installs it too, since the tests
  run from `src/`, and `scripts/smoke.sh` checks that the wheel brings itself and it alone.
- A class that the library makes raises a `TypeError` for any arguments, and so does its
  `__init_subclass__`. The text and the options a caller gives are taken as plain `str` and `int`
  before any operator runs on them.
- The tables are generated: change `scripts/generate_tables.py` or the hub's data, and write them
  again. A hand edit fails `test_the_tables_are_current`.
- Line one of a commit is the change, and a trailer names the hub's issue: `Refs
  ltr8-io/ltr8-unicode-identifier#N`.

## Invariants

Each is easy to break silently; the test that holds it is named.

- **Every case of the suite is asked, and passes**: 2,478 at the pin, of version 3 of the case
  format. On a host of Unicode 15.0 the 296 of `octets` and the 111 of `joiners` are declared and
  skipped, and on every other host the 296 alone; the 55 of a lone surrogate and the 68 of `count`
  are run. The suite's reader is `tests/hub/`, the same bytes in every Python port, and
  `tests/hub_adapter.py` is this port's adapter of it, the one file that names the library for it.
  The count of each file and each capability is asserted, and the capabilities, the README's tables
  and its own sections are held to the adapter's listing both ways
  (`test_hub_suite.py::test_the_suite_passes`). Each case is asked of every read of the format of
  no option, of `STANDARD` and of one made with the reader's caller refusals, of a `str` and of a
  range of one, of the write of a text and its check, and of the write again of each value read
  again; each figure of the run is the adapter's exactly, of a host of 15.0 and of one past it, and
  held to a count of the case files (`::test_the_figures_are_counted_from_the_cases`). A refusal is
  compared exactly, its kind, its rule or constraint, its index, its count and its bound, of a read
  and of a write, and holds nothing of the caller's text or its surroundings in a range.
- **What no reader can hold is listed** in the run's notes, under `NOT HELD:`, for an assessor to
  read against the hub's README: each section of the README that the adapter states as a string,
  which says what the reader asks of it, or that it asks a port nothing; the parts of the input
  that a refusal must not hold, which are the whole text; the reads where moving those parts gives
  another refusal, so that the words of the two cannot be compared; and `unicode_ceiling`, 18.0,
  the newest version the hub states its answers for, which the reader does not read from the
  README. No write declines a value, so no line of a write declined is listed.
- **A suite that is not fetched, or is of another commit, fails** and never skips
  (`::test_a_checkout_at_another_commit_or_none_is_a_fault`,
  `::test_the_environment_names_a_checkout_held_to_the_pin`). Each plant the hub's tool makes, and
  each table of the README planted, fails the reader by the hold it names
  (`::test_each_plant_of_the_hub_fails_by_its_hold`,
  `::test_each_table_of_the_readme_is_held_both_ways`), and so does an answer planted in the
  library (`::test_each_entry_planted_wrong_fails`, `::test_each_entry_left_out_fails`).
- **The suite's reader passes over nothing it does not know**: `tests/hub/test_reader.py` runs it
  over a made-up library and hub (`tests/hub/made_up.py`). No test is skipped (`tests/conftest.py`,
  `tests/hub/test_reader.py::test_no_test_is_skipped`).
- **A refusal holds nothing of the text**: not its message, `args`, attributes, `__context__`,
  `__cause__` nor pickle, and no character of it written, escaped or named by its code point.
  `test_a_refusal_holds_nothing_of_the_text`,
  `test_a_refusal_holds_no_character_of_the_text_written_or_named`.
- **A refusal is made again only by its constructor**, which judges each argument.
  `test_an_error_made_by_hand_or_by_a_pickle_is_judged`.
- **An index is an `int` for every refusal of a text**, in code points, and into the text passed
  from its start, never into the value that the form made. Where the form changed the text, it is
  the start of the character written whose form holds the character refused (`_written.py`, the
  Java's `WrittenIndex`, bisected, SHRINK 4). `test_an_index_is_an_int_for_every_rule`,
  `test_a_form_that_changes_the_text_gives_an_index_into_the_text_and_not_its_value`,
  `tests/test_written_index.py`.
- **A length is in code points**, a lone surrogate being one, as ltr8-unicode-units counts it.
  `min_length` and `max_length` count the value that the form makes, and are judged after the form
  and before the profile; a limit is held at, one under and one over, for characters of one to four
  octets (`test_a_length_is_in_code_points_whatever_the_octets_of_each`,
  `test_a_length_counts_the_value_that_the_form_makes_and_not_the_text`,
  `test_a_length_is_judged_on_the_value_before_the_profile_and_a_minimum_first`).
- **A text over 8,192 code points is a limit**, an `IdentifierLimitError` with the figure and the
  index of the 8,193rd code point, counted before the form and before anything else of the text. It
  is judged on the range `pos` and `endpos` give, and its index is into the whole text. The reader
  holds the hub's list of limits to exactly this one and the next
  (`test_a_text_over_the_input_ceiling_is_a_limit_at_the_8193rd_code_point`,
  `test_the_input_ceiling_counts_the_text_before_its_form_and_in_code_points`,
  `test_the_input_ceiling_is_judged_before_a_lone_surrogate_and_before_the_form`,
  `test_the_input_ceiling_is_the_ranges_and_its_index_is_into_the_whole_text`,
  `test_the_hub_lists_exactly_the_two_limits_and_this_port_has_their_kind`,
  `test_each_case_of_the_input_ceiling_is_refused_as_the_limit_with_its_figure_and_index`).
- **More than 30 marks in a row is a limit**, an `IdentifierLimitError` whose `limit` is
  `'MARKS_IN_A_ROW'`, `bound` 30 and `index` the run's first mark, in code points of the text
  passed. The count is of the text as it is written, under every form: a mark is `Mn`, `Mc` or `Me`
  by the host, or U+FF9E or U+FF9F; a default ignorable that is no mark neither counts nor ends a
  run. The order is the ceiling, a lone surrogate, the marks, the form, `min_length` and then
  `max_length` on the value, and the profile (`_long_run` in `_read.py`;
  `test_more_than_30_marks_in_a_row_is_a_limit_at_the_first_of_the_run`,
  `test_a_mark_is_a_character_of_category_mn_mc_or_me_and_u_ff9e_and_u_ff9f`,
  `test_a_default_ignorable_that_is_no_mark_neither_counts_nor_ends_a_run`,
  `test_marks_in_a_row_are_judged_under_every_form_and_before_it`,
  `test_marks_in_a_row_follow_the_ceiling_and_a_lone_surrogate_and_precede_the_rest`,
  `test_marks_in_a_row_are_counted_in_the_range_and_the_index_is_into_the_whole_text`,
  `test_each_case_of_marks_in_a_row_is_refused_as_the_limit_with_its_figure_and_index`). It bounds
  the host's sort to 63 non-starters, so a format is linear on every host.
- **The default length is 256 and the upper bound 2,048.**
  `test_the_default_length_is_256_and_the_upper_bound_is_2048`.
- **A lone surrogate is refused before the form is applied**, and before the value's length, since
  it has no value. `test_a_lone_surrogate_is_refused_before_the_form_is_applied`,
  `test_a_lone_surrogate_is_refused_before_the_length_of_the_value`.
- **A subclass of `str` is read as the `str` it holds**, and so is an `int` option. No method of a
  subclass is called by a read, a write or a check; a type is asked of `type()`, not of
  `isinstance`, which an object's `__class__` can answer; a named option is made a plain `str` by
  `str.__str__` before it is judged, so no `__eq__`, `__hash__` or `__str__` of it is called.
  `test_a_str_subclass_is_taken_as_the_str_it_holds`,
  `test_an_option_given_as_an_int_subclass_is_held_as_the_int`, `tests/test_subclasses.py`.
- **Equal options and the same refusals are one format**: one `hash`, `repr` and pickle, and a
  length at its default is a length not set.
  `test_a_format_is_one_by_its_options_and_pickles_and_copies_by_them`,
  `test_a_format_equals_another_by_its_options_and_its_refusals`.
- **A pickle is judged by the constructor.**
  `test_a_pickle_made_by_hand_is_judged_as_the_constructor_judges`,
  `test_a_pickle_of_a_format_made_by_hand_is_judged_by_its_constructor`.
- **No class of the library is subclassed.** `test_a_profile_cannot_be_changed_or_subclassed`.
- **A refusal of the caller's is handed the very text and its range**, the format and why, and a
  read's `syntax` the value the form made and the index in it, or `None` for both; a write's
  `length` is handed no text. The exception it answers is raised outside any `except`.
  `test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why`,
  `test_a_write_refusal_is_handed_the_text_and_the_length_none`.
- **A quiet read and a check raise nothing in the library's frames, and call no refusal.**
  `test_a_quiet_read_and_the_check_call_no_refusal_and_raise_nothing`.
- **What a format reads it writes as given**, and the identifier read is written as itself, but
  where a form lengthens a run of marks past the limit: that identifier is refused
  `MARKS_IN_A_ROW` when written, the owner's choice of 2026-12-16 (the hub's `docs/answers.md`,
  Marks in a row). The one write is the bare `write`, of no range, and its check `is_writable`
  takes the range `is_valid` takes. `test_what_a_format_reads_it_writes_and_reads_again`.
- **The writes of version 3 of the case format are held by the port's own tests too**: the
  identifier read, written as itself or refused for a run its form lengthened past 30, and a value
  refused for a length, written again.
  `test_the_identifier_read_is_written_as_itself_or_refused_for_the_run_a_form_lengthened`,
  `test_a_value_refused_for_a_length_is_refused_so_when_written_again`,
  `test_a_value_of_no_identifier_is_not_written_again`.
- **The tables are what the hub's data makes**, and answer as the files do.
  `test_the_tables_are_current`, `test_identifier_status_is_the_file_of_the_version`,
  `test_a_skeleton_is_what_the_confusables_file_maps`.
- **The host's properties are the host's**, for every code point.
  `test_the_xid_properties_are_the_hosts_of_every_code_point`.
- **A joiner is permitted by UTS #39's contexts, each held to one script.**
  `test_a_joiner_is_permitted_in_the_contexts_of_uts_39`.
- **The dearest text of each entry point is looked for, and its cost is the README's.** Time is no
  worse than linear and a kept value holds no more than its size.
  `test_the_dearest_text_of_each_entry_point_holds_what_the_readme_states`,
  `test_a_kept_value_holds_no_more_than_its_size`.
- **No pattern is possessive**, for CPython 3.11.0 to 3.11.4 mis-compiles one.
  `test_no_pattern_of_the_library_is_a_possessive_one`.
- **The surface is these names**, and every hint of it resolves.
  `test_the_surface_is_exactly_these_names`, `test_every_hint_of_the_surface_resolves`.
- **The README's examples run and answer as they say.** `test_the_examples_answer_as_written`.
- **Only `Unicode.runtime()` picks the version below a host the library does not carry, and warns
  once.** The properties and the forms stay the host's.
  `test_a_host_the_library_does_not_carry_is_judged_by_the_version_below_once`.
