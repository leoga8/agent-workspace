#!/bin/bash
# test-daily-open-tools.sh
# Self-check for vault-queries.py and set-frontmatter.py on a throwaway vault (generic names). Exits non-zero on the first failure.
# Usage: ./test-daily-open-tools.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
Q="$HERE/vault-queries.py"
S="$HERE/set-frontmatter.py"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
fail() { echo "FAIL: $1"; exit 1; }
tab=$'\t'
mkdir -p "$T/raw/tasks" "$T/raw/projects" "$T/raw/templates" "$T/raw/tickets/linear-ABC-1" "$T/raw/tickets/20260101-slug" "$T/raw/tickets/linear-ABC-2" "$T/.obsidian"

mk() { printf '%s\n' "$2" > "$T/$1"; }
mk raw/tasks/late.md        $'---\ntags: [task]\nstatus: active\ndue: 2026-12-10\n---\nbody'
mk raw/tasks/today.md       $'---\ntags:\n  - task\nstatus: active\ndue: 2026-12-21T09:00:00\n---\nbody'
mk raw/tasks/done-late.md   $'---\ntags: [task]\nstatus: done\ndue: 2026-12-01\n---\nbody'
mk raw/tasks/nodue.md       $'---\ntags: [task]\nstatus: active\ndue:\n---\nbody'
mk raw/projects/proj-late.md   $'---\ntags: [project]\nstatus: active\ndue: 2026-12-20\n---\nbody'
mk raw/projects/proj-future.md $'---\ntags: [project]\nstatus: active\ndue: 2027-01-05\n---\nbody'
mk raw/projects/proj-none.md   $'---\ntags: [project]\nstatus: active\n---\nbody'
mk raw/projects/proj-done.md   $'---\ntags: [project]\nstatus: done\n---\nbody'
mk raw/templates/tpl.md     $'---\ntags: [task]\nstatus: active\ndue: 2020-01-01\n---\nbody'
mk .obsidian/hidden.md      $'---\ntags: [task]\nstatus: active\ndue: 2020-01-01\n---\nbody'
mk raw/tickets/linear-ABC-1/linear-ABC-1.md   $'---\ntags: [ticket]\nstatus: running\nplanner: assistant\ndue: 2026-12-24T10:00:00\n---\nbody'
mk raw/tickets/20260101-slug/20260101-slug.md $'---\ntags: [ticket]\nstatus: planned\n---\nbody'
mk raw/tickets/linear-ABC-2/linear-ABC-2.md   $'---\ntags: [ticket]\nstatus: reported\n---\nbody'
mk raw/tickets/linear-ABC-1/report.md         $'---\ntags: [ticket]\nstatus: running\n---\nbody'

run() { python3 -I "$Q" "$@"; }
has()   { printf '%s\n' "$1" | grep -qxF "$2" || fail "$3: missing row [$2]"; }
hasnt() { printf '%s\n' "$1" | grep -qF "$2" && fail "$3: unexpected [$2]"; return 0; }

out="$(run overdue "$T" --today 2026-12-21)" || fail "overdue exited $?"
has "$out" "late${tab}raw/tasks/late.md${tab}task${tab}2026-12-10${tab}11" "overdue task"
has "$out" "proj-late${tab}raw/projects/proj-late.md${tab}project${tab}2026-12-20${tab}1" "overdue project"
for n in today done-late nodue proj-future proj-none proj-done tpl hidden; do hasnt "$out" "${n}${tab}" "overdue $n"; done
[ "$(printf '%s\n' "$out" | sed -n 2p | cut -f1)" = "late" ] || fail "most overdue first"
echo "ok  overdue: strictly before today, active only, templates and hidden folders skipped, most overdue first"

out="$(run delta "$T" --today 2026-12-21)" || fail "delta exited $?"
has "$out" "proj-future${tab}raw/projects/proj-future.md${tab}project${tab}2027-01-05" "future due"
has "$out" "proj-none${tab}raw/projects/proj-none.md${tab}project${tab}none" "no due"
for n in proj-late proj-done late today nodue; do hasnt "$out" "${n}${tab}" "delta $n"; done
echo "ok  delta: active projects with no due date or a future one"

out="$(run tickets "$T")" || fail "tickets exited $?"
has "$out" "linear-ABC-1${tab}raw/tickets/linear-ABC-1/linear-ABC-1.md${tab}running${tab}2026-12-24${tab}assistant" "running ticket"
has "$out" "20260101-slug${tab}raw/tickets/20260101-slug/20260101-slug.md${tab}planned${tab}none${tab}-" "ticket without due and planner"
hasnt "$out" "linear-ABC-2" "reported ticket"; hasnt "$out" "report.md" "non-ticket file in a ticket folder"
[ "$(printf '%s\n' "$out" | sed -n 2p | cut -f1)" = "linear-ABC-1" ] || fail "dated tickets first"
echo "ok  tickets: open ones only, other files in a ticket folder skipped"

out="$(run overdue "$T/raw/tickets" --today 2026-12-21)"; [ "$(printf '%s\n' "$out" | wc -l | tr -d ' ')" = 1 ] || fail "no rows should print only the header"
echo "ok  no rows prints only the header"

run bogus "$T" >/dev/null 2>&1; [ $? -eq 1 ] || fail "unknown command should exit 1"
run overdue "$T/none" >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing vault should exit 1"
run overdue "$T" --today nope >/dev/null 2>&1; [ $? -eq 1 ] || fail "bad --today should exit 1"
echo "ok  vault-queries bad input exits 1"

# --- set-frontmatter.py ---
N="$T/raw/tasks/late.md"
[ "$(python3 -I "$S" --get "$N" due)" = "2026-12-10" ] || fail "--get due"
[ "$(python3 -I "$S" --get "$N" missing)" = "" ] || fail "--get of an absent key should be empty"
out="$(python3 -I "$S" "$N" due 2026-12-22)" || fail "set exited $?"
[ "$out" = "set: due: 2026-12-10 -> 2026-12-22" ] || fail "set message [$out]"
[ "$(python3 -I "$S" --get "$N" due)" = "2026-12-22" ] || fail "read-back after set"
grep -qx 'status: active' "$N" && grep -qx 'tags: \[task\]' "$N" && grep -qx 'body' "$N" || fail "other lines must be untouched"
python3 -I "$S" "$N" status done >/dev/null; [ "$(python3 -I "$S" --get "$N" status)" = "done" ] || fail "set status"
python3 -I "$S" "$N" priority 1-high >/dev/null; [ "$(python3 -I "$S" --get "$N" priority)" = "1-high" ] || fail "add a missing key"
[ "$(sed -n '1p;$p' "$N" | head -1)" = "---" ] || fail "frontmatter must still start the note"
python3 -I "$S" "$T/raw/tasks/nodue.md" due 2026-12-30 >/dev/null; [ "$(python3 -I "$S" --get "$T/raw/tasks/nodue.md" due)" = "2026-12-30" ] || fail "set an empty value"
echo "ok  set-frontmatter: replace, add, empty value, other lines untouched, read-back"

printf 'no frontmatter here\n' > "$T/plain.md"
python3 -I "$S" "$T/plain.md" due x >/dev/null 2>&1; [ $? -eq 1 ] || fail "a note without frontmatter should exit 1"
printf -- '---\nkey: v\n' > "$T/open.md"
python3 -I "$S" "$T/open.md" due x >/dev/null 2>&1; [ $? -eq 1 ] || fail "an unclosed frontmatter should exit 1"
python3 -I "$S" "$T/none.md" due x >/dev/null 2>&1; [ $? -eq 1 ] || fail "a missing note should exit 1"
python3 -I "$S" "$N" "bad key" x >/dev/null 2>&1; [ $? -eq 1 ] || fail "an invalid key should exit 1"
python3 -I "$S" "$N" due $'a\nb' >/dev/null 2>&1; [ $? -eq 1 ] || fail "a multi-line value should exit 1"
echo "ok  set-frontmatter bad input exits 1"
echo "all passed"
