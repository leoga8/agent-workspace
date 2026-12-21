#!/bin/bash
# test-session-start.sh
# Self-check for session-start.sh on a throwaway context folder (generic names). Exits non-zero on the first failure.
# Usage: ./test-session-start.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TOOL="$HERE/session-start.sh"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

fail() { echo "FAIL: $1"; exit 1; }
tab=$'\t'
code() { "$TOOL" "$@" >/dev/null 2>&1; echo $?; }

# empty folder with a style query: no schema CSVs -> exit 2
mkdir "$T/empty"; touch "$T/empty/example-query.sql"
[ "$(code --context "$T/empty")" = 2 ] || fail "no CSVs should exit 2"
echo "ok  no schema CSVs exits 2"

# example-* CSVs are skipped
mkdir "$T/ex"; touch "$T/ex/example-schema.csv" "$T/ex/example-query.sql"
[ "$(code --context "$T/ex")" = 2 ] || fail "example-* only should exit 2"
echo "ok  example-* is skipped"

# a context with three schemas: dbml, md fallback, no ERD
C="$T/ctx"; mkdir "$C"
touch "$C/alpha-schema.csv" "$C/alpha-erd.dbml" "$C/alpha-erd.md" "$C/beta-schema.csv" "$C/beta-erd.md" "$C/gamma-schema.csv" "$C/example-query.sql"
out="$("$TOOL" --context "$C")" || fail "listing exited $?"
printf '%s\n' "$out" | grep -qxF "alpha${tab}alpha-schema.csv${tab}dbml" || fail "alpha should prefer dbml"
printf '%s\n' "$out" | grep -qxF "beta${tab}beta-schema.csv${tab}md" || fail "beta should fall back to md"
printf '%s\n' "$out" | grep -qxF "gamma${tab}gamma-schema.csv${tab}missing" || fail "gamma should have no ERD"
printf '%s\n' "$out" | grep -qxF "# style $C/example-query.sql" || fail "style should fall back to example-query.sql"
printf '%s\n' "$out" | grep -qxF "# default-schemas -" || fail "default-schemas should be -"
echo "ok  listing, dbml over md, missing ERD, style fallback"

# own style query and default-schemas win
touch "$C/query-style.sql" "$C/default-schemas.md"
out="$("$TOOL" --context "$C")"
printf '%s\n' "$out" | grep -qxF "# style $C/query-style.sql" || fail "query-style.sql should win"
printf '%s\n' "$out" | grep -qxF "# default-schemas $C/default-schemas.md" || fail "default-schemas.md should be named"
echo "ok  own style query and default-schemas"

# --require
[ "$(code --context "$C" --require alpha,beta)" = 0 ] || fail "alpha,beta should pass"
[ "$(code --context "$C" --require alpha,gamma)" = 3 ] || fail "gamma has no ERD: exit 3"
[ "$(code --context "$C" --require nope)" = 3 ] || fail "unknown schema: exit 3"
echo "ok  --require"

# bad input exits 1
[ "$(code --context "$T/none")" = 1 ] || fail "missing context folder should exit 1"
mkdir "$T/nostyle"; touch "$T/nostyle/a-schema.csv"
[ "$(code --context "$T/nostyle")" = 1 ] || fail "no style query should exit 1"
[ "$(code --bogus)" = 1 ] || fail "unknown option should exit 1"
echo "ok  bad input exits 1"
echo "all passed"
