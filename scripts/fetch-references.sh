#!/usr/bin/env bash
# Brings what this port reads of the hub into .suite/, at the one commit HUB_PIN names:
#
#   .suite/ucd/                    the Unicode data files that the tables are generated from
#   .suite/conformance/cases/      the conformance suite, which the tests read
#   .suite/conformance/tools/      the hub's tools, whose plants of wrong answers the tests run
#   .suite/PIN                     the commit, which the reader (tests/hub/suite.py) holds to the
#                                  pin its adapter states (tests/hub_adapter.py)
#
# HUB_PIN is the port's one pin, the line the hub's scripts/check-ucd.sh reads; the suite's reader
# (tests/hub_adapter.py) reads it from here too.
#
# The files come from the sibling checkout ../ltr8-unicode-identifier when it holds the commit,
# read from the commit and never from its working tree, and otherwise from GitHub, with no token.
# A .suite/ already at the pin is left alone; any other is replaced whole. On failure the .suite/
# there was stays as it was, and nothing half-fetched is left.
set -euo pipefail

HUB_PIN="ec686f6255a1928665003d5ad969ce2b243de3cf"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SUITE="$ROOT/.suite"
NAME="ltr8-unicode-identifier"
HUB="$ROOT/../$NAME"
WANTED=(ucd conformance)

fail() {
  echo "fetch-references: $*" >&2
  exit 1
}

pin="$HUB_PIN"

if [ -d "$SUITE/ucd" ] && [ -d "$SUITE/conformance/cases" ] && [ -d "$SUITE/conformance/tools" ] \
  && [ -f "$SUITE/PIN" ] && [ "$(cat "$SUITE/PIN")" = "$pin" ]; then
  echo "fetch-references: .suite/ is already at $pin"
  exit 0
fi

# Staged beside .suite/, on the same file system, so that the new suite takes its place by a rename.
stage="$(mktemp -d "$ROOT/.suite.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/tree"

# The archive is written to a file and unpacked from it. In a pipe, macOS's tar stops reading at the
# end of the archive, and a writer that is not done with its padding is then ended by SIGPIPE.
archive="$stage/archive"

if git -C "$HUB" cat-file -e "$pin^{commit}" 2>/dev/null; then
  echo "fetch-references: taking $pin from $HUB"
  git -C "$HUB" archive --format=tar --output="$archive" "$pin" "${WANTED[@]}" \
    && tar -xf "$archive" -C "$stage/tree" \
    || fail "could not read ${WANTED[*]} at $pin from $HUB"
  source_tree="$stage/tree"
else
  url="https://codeload.github.com/ltr8-io/$NAME/tar.gz/$pin"
  echo "fetch-references: taking $pin from $url"
  curl --fail --silent --show-error --location --retry 3 --output "$archive" "$url" \
    || fail "could not fetch $pin from GitHub"
  # The tarball's one top directory is the repository's name and the commit.
  members=()
  for wanted in "${WANTED[@]}"; do
    members+=("$NAME-$pin/$wanted")
  done
  # macOS's tar unpacks an archive that lacks its last few octets, and gzip refuses it.
  gzip -t "$archive" \
    && tar -xzf "$archive" -C "$stage/tree" "${members[@]}" \
    || fail "the archive of $pin from GitHub is cut short, or lacks ${WANTED[*]}"
  source_tree="$stage/tree/$NAME-$pin"
fi

[ -d "$source_tree/ucd" ] || fail "$pin holds no ucd/"
shopt -s nullglob
files=("$source_tree"/conformance/cases/*.json)
[ "${#files[@]}" -gt 0 ] || fail "conformance/cases at $pin holds no .json file"
[ -f "$source_tree/conformance/tools/ltr8cases.py" ] \
  || fail "conformance/tools at $pin holds no ltr8cases.py"

mv "$source_tree/ucd" "$stage/ucd"
mv "$source_tree/conformance" "$stage/conformance"
rm -rf "$stage/tree" "$archive"
printf '%s\n' "$pin" > "$stage/PIN"
chmod 755 "$stage"

rm -rf "$SUITE"
mv "$stage" "$SUITE"
echo "fetch-references: .suite/ is at $pin, ${#files[@]} files of cases"
