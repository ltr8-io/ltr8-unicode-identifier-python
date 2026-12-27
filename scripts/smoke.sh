#!/usr/bin/env bash
# Installs the wheel built into dist/ into a fresh virtual environment and imports it from outside
# the source tree. The tests run against src/, so nothing else finds a module, the type marker or a
# licence file the wheel leaves out.
#
# Build first (python -m build). PYTHON names the interpreter the environment is made with.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

shopt -s nullglob
wheels=("$ROOT"/dist/ltr8_unicode_identifier-*.whl)
if [ "${#wheels[@]}" -ne 1 ]; then
  echo "smoke: expected one wheel in dist/, found ${#wheels[@]}; build first" >&2
  exit 1
fi

"$PYTHON" -m venv "$WORK/venv"
VENV_PYTHON="$WORK/venv/bin/python"

packages() {
  "$VENV_PYTHON" -m pip list --format=freeze --disable-pip-version-check
}

echo "==> one dependency, ltr8-unicode-units, which has none"
before="$(packages)"
# The wheel's dependency is fetched from the index, and nothing else may come with it.
"$VENV_PYTHON" -m pip install --quiet --disable-pip-version-check "${wheels[0]}"
added="$(comm -13 <(printf '%s\n' "$before" | sort) <(packages | sort) | cut -d= -f1 | sort)"
if [ "$added" != "$(printf 'ltr8-unicode-identifier\nltr8-unicode-units')" ]; then
  echo "smoke: the wheel installed more than itself and ltr8-unicode-units" >&2
  printf '%s\n' "$added" >&2
  exit 1
fi

cat > "$WORK/check.py" <<'PY'
import pathlib
import sys

import ltr8.unicode_identifier
from ltr8.unicode_identifier import (
    IdentifierFormat,
    IdentifierLimitError,
    IdentifierProfile,
    IdentifierSyntaxError,
    Unicode,
    normalize,
)

installed = pathlib.Path(ltr8.unicode_identifier.__file__).resolve()
if not installed.is_relative_to(pathlib.Path(sys.prefix).resolve()):
    sys.exit(f"imported from {installed}, not from the environment")

fmt = IdentifierFormat(profile=IdentifierProfile(normalization="NFKC_CASEFOLD"))
if fmt.read_identifier("ABC") != "abc" or fmt.write_str("ABC") != "ABC":
    sys.exit("the form was not applied, or the text not written as given")
if IdentifierFormat(max_length=3).is_valid("abcd"):
    sys.exit("a text past max_length was read")
try:
    fmt.read_identifier("a" * 8193)
except IdentifierLimitError as error:
    if (error.limit, error.bound, error.index) != ("INPUT_LENGTH", 8192, 8192):
        sys.exit(f"refused for {error.limit} {error.bound} at {error.index}")
else:
    sys.exit("a text past the input ceiling was read")
try:
    fmt.read_identifier("q" + "\u0301" * 31)
except IdentifierLimitError as error:
    if (error.limit, error.bound, error.index) != ("MARKS_IN_A_ROW", 30, 1):
        sys.exit(f"refused for {error.limit} {error.bound} at {error.index}")
else:
    sys.exit("a text of 31 marks in a row was read")
try:
    fmt.read_identifier("a b")
except IdentifierSyntaxError as error:
    if (error.rule, error.index) != ("NOT_IDENTIFIER_CHARACTER", 1):
        sys.exit(f"refused for {error.rule} at {error.index}")
else:
    sys.exit("a space was not refused")
unicode = Unicode.of("16.0")
if unicode.skeleton("p\u0430ypal") != "paypal" or normalize("NFD", "\u00e9") != "e\u0301":
    sys.exit("a table was not read")
PY

cat > "$WORK/package.py" <<'PY'
import importlib.metadata
import pathlib
import sys

import ltr8.unicode_identifier

if not (pathlib.Path(ltr8.unicode_identifier.__file__).parent / "py.typed").is_file():
    sys.exit("no py.typed")

distribution = importlib.metadata.distribution("ltr8-unicode-identifier")
licence_files = distribution.metadata.get_all("License-File") or []
for name in ("LICENSE", "NOTICE", "LICENSE-unicode.txt"):
    if name not in licence_files:
        sys.exit(f"the metadata names no {name}: {licence_files}")
    if not distribution.read_text(f"licenses/{name}"):
        sys.exit(f"the distribution carries no {name}")
# ltr8 is shared with the other libraries of the family. A file of its own there, ltr8/__init__.py
# above all, would hide ltr8.uuid and the rest.
stray = [
    str(file)
    for file in distribution.files or sys.exit("the distribution lists no files")
    if file.parts[:2] != ("ltr8", "unicode_identifier") and not file.parts[0].endswith(".dist-info")
]
if stray:
    sys.exit(f"the wheel holds files outside ltr8/unicode_identifier: {stray}")
if distribution.metadata["License-Expression"] != "Apache-2.0":
    sys.exit(f"licence {distribution.metadata['License-Expression']}")
PY

# Isolated, and from a directory that is not the checkout, so only the environment is importable.
echo "==> imports from outside the source tree, reads and refuses"
(cd "$WORK" && "$VENV_PYTHON" -I check.py)

echo "==> carries its type marker, licence and notice, and nothing outside ltr8/unicode_identifier"
(cd "$WORK" && "$VENV_PYTHON" -I package.py)

echo "smoke: OK"
