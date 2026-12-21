#!/bin/bash
# test-classify-inbox.sh
# Self-check for classify-inbox.py on a throwaway vault. Prints "ok" lines and exits non-zero on the first failure.
# Usage: ./test-classify-inbox.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TOOL="$HERE/classify-inbox.py"
V="$(mktemp -d)"
trap 'rm -rf "$V"' EXIT

mkdir -p "$V/add" "$V/raw/tasks" "$V/raw/books" "$V/raw/daily/2026/12" "$V/raw/_important"

note() { printf '%s\n' "$2" > "$V/add/$1"; }

note task-ok.md       $'---\ntags:\n  - task\nstatus: active\npriority: 2\ndue: 2026-12-31\n---\nbody'
note task-gap.md      $'---\ntags: [task]\nstatus: active\ndue:\n---\nbody'
note book.md          $'---\ntags: book\nauthor: A\nstatus: read\n---\nbody'
note two-tags.md      $'---\ntags: [task, book]\n---\nbody'
note no-tags.md       $'---\ntitle: x\n---\nbody'
note no-frontmatter.md 'just text'
note no-folder.md     $'---\ntags: [game]\nstatus: x\n---\nbody'
note daily-ok.md      $'---\ntags: [daily]\ndate: 2026-12-19\n---\nbody'
note daily-nodate.md  $'---\ntags: [daily]\n---\nbody'

fail() { echo "FAIL: $1"; exit 1; }
out="$(python3 -I "$TOOL" "$V")" || fail "classify exited $?"
row() { printf '%s\n' "$out" | awk -F'\t' -v f="$1" '$1==f'; }
expect_row() { [ "$(row "$1")" = "$2" ] || fail "$1: got [$(row "$1")] want [$2]"; echo "ok  $1"; }

tab=$'\t'
expect_row task-ok.md        "task-ok.md${tab}task${tab}raw/tasks/${tab}-${tab}ok"
expect_row task-gap.md       "task-gap.md${tab}task${tab}raw/tasks/${tab}priority,due${tab}ok"
expect_row book.md           "book.md${tab}book${tab}raw/books/${tab}-${tab}ok"
expect_row two-tags.md       "two-tags.md${tab}task|book${tab}-${tab}-${tab}needs-classification"
expect_row no-tags.md        "no-tags.md${tab}-${tab}-${tab}-${tab}needs-classification"
expect_row no-frontmatter.md "no-frontmatter.md${tab}-${tab}-${tab}-${tab}needs-classification"
expect_row no-folder.md      "no-folder.md${tab}-${tab}-${tab}-${tab}needs-classification"
expect_row daily-ok.md       "daily-ok.md${tab}daily${tab}raw/daily/2026/12/${tab}-${tab}ok"
expect_row daily-nodate.md   "daily-nodate.md${tab}daily${tab}-${tab}date${tab}ok"

# --type forces a type; --keys-only counts an empty value as present; --check turns problems into exit 4
python3 -I "$TOOL" --check --keys-only --type task "$V" task-gap.md >/dev/null; [ $? -eq 4 ] || fail "--check should exit 4 for a missing key"
printf '%s\n' $'---\nstatus: a\npriority:\ndue:\n---' > "$V/add/filled.md"
python3 -I "$TOOL" --check --keys-only --type task "$V" filled.md >/dev/null || fail "--keys-only should accept empty values"
echo "ok  --type, --keys-only, --check"

# bad input exits non-zero with a message
python3 -I "$TOOL" "$V/nope" >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing vault should exit 1"
python3 -I "$TOOL" --map "$V/none.tsv" "$V" >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing map should exit 1"
python3 -I "$TOOL" --type nope "$V" >/dev/null 2>&1; [ $? -eq 1 ] || fail "unknown type should exit 1"
python3 -I "$TOOL" "$V" ghost.md >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing note should exit 1"
echo "ok  bad input exits 1"

# empty inbox exits 3
rm "$V"/add/*.md
python3 -I "$TOOL" "$V" >/dev/null; [ $? -eq 3 ] || fail "empty inbox should exit 3"
echo "ok  empty inbox exits 3"
echo "all passed"
