#!/bin/bash
# test-due-bills.sh
# Self-check for due-bills.py on a throwaway vault and vendor list (generic names). Exits non-zero on the first failure.
# Usage: ./test-due-bills.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
TOOL="$HERE/due-bills.py"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/raw/bills"

cat > "$T/vendors.txt" <<'EOF'
# Monthly recurring bills
Vendor A
Vendor B   # property Prop B
# Ad-hoc (one-time or irregular - month of renewal noted inline)
# Format: Vendor   # month(s)[, day DD][, yearly][, property VALUE]
Vendor C   # January, September
Vendor D   # November, day 20, yearly, property pd (replaces old name)
Vendor E   # as needed (last: August 2026)
Vendor F   # April, day 15, yearly
EOF

touch "$T/raw/bills/Vendor A - 2026-01.md" "$T/raw/bills/Vendor C 1st half - 2026-01.md" "$T/raw/bills/Vendor G extra - 2026-01.md" "$T/raw/bills/Vendor Z - 2026-01.md" \
      "$T/raw/bills/Vendor Y - 2025-12.md" "$T/raw/bills/Vendor Q - 2025-11.md" \
      "$T/raw/bills/Vendor F - 2026.md"

fail() { echo "FAIL: $1"; exit 1; }
tab=$'\t'
run() { python3 -I "$TOOL" --vendors "$T/vendors.txt" "$@"; }
has() { printf '%s\n' "$1" | grep -qxF "$2" || fail "$3: missing row [$2]"; }
hasnt() { printf '%s\n' "$1" | grep -qF "$2" && fail "$3: unexpected [$2]"; return 0; }

out="$(run "$T" 2026-01)" || fail "2026-01 exited $?"
has  "$out" "Vendor A${tab}2026-01-01${tab}-${tab}Vendor A - 2026-01.md${tab}exists${tab}-" "monthly, exists"
has  "$out" "Vendor B${tab}2026-01-01${tab}--property \"Prop B\"${tab}Vendor B - 2026-01.md${tab}missing${tab}-" "monthly with property"
has  "$out" "Vendor C${tab}2026-01-01${tab}-${tab}Vendor C - 2026-01.md${tab}similar${tab}Vendor C 1st half - 2026-01.md" "near match, not silently missing"
hasnt "$out" "Vendor D" "January"; hasnt "$out" "Vendor E" "January"; hasnt "$out" "Vendor F" "January"
echo "ok  2026-01"

out="$(run "$T" 2026-11)" || fail "2026-11 exited $?"
has  "$out" "Vendor D${tab}2026-11-20${tab}--day 20 --yearly --property \"pd\"${tab}Vendor D - 2026.md${tab}missing${tab}-" "yearly with day, property, remark"
hasnt "$out" "Vendor C" "November"
echo "ok  2026-11 (yearly, day, property, parenthetical ignored)"

out="$(run "$T" 2026-04)" || fail "2026-04 exited $?"
has  "$out" "Vendor F${tab}2026-04-15${tab}--day 15 --yearly${tab}Vendor F - 2026.md${tab}exists${tab}-" "yearly note found by year"
echo "ok  2026-04 (yearly existing)"

out="$(run "$T" 2026-08)" || fail "2026-08 exited $?"
hasnt "$out" "Vendor E" "August (remark mentions a month)"
echo "ok  2026-08 (a month inside a remark does not count)"

out="$(run --unlisted "$T" 2026-01)" || fail "--unlisted exited $?"
has  "$out" "Vendor Z${tab}Vendor Z - 2026-01.md" "unlisted this month"
has  "$out" "Vendor Y${tab}Vendor Y - 2025-12.md" "unlisted previous month"
hasnt "$out" "Vendor Q" "older than the previous month"; hasnt "$out" "Vendor A" "listed vendor"
hasnt "$out" "Vendor C 1st half" "a near match of a listed vendor is not unlisted"
has  "$out" "Vendor G extra${tab}Vendor G extra - 2026-01.md" "unrelated unlisted note still reported"
echo "ok  --unlisted"

python3 -I "$TOOL" --vendors "$T/vendors.txt" "$T/nope" >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing vault should exit 1"
python3 -I "$TOOL" --vendors "$T/vendors.txt" "$T" 2026-13 >/dev/null 2>&1; [ $? -eq 1 ] || fail "bad month should exit 1"
python3 -I "$TOOL" --vendors "$T/none.txt" "$T" 2026-01 >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing vendor list should exit 1"
printf 'Vendor X\n' > "$T/bad.txt"
python3 -I "$TOOL" --vendors "$T/bad.txt" "$T" 2026-01 >/dev/null 2>&1; [ $? -eq 1 ] || fail "vendor before a section should exit 1"
printf '# Monthly\nVendor X # day 40\n' > "$T/bad2.txt"
python3 -I "$TOOL" --vendors "$T/bad2.txt" "$T" 2026-01 >/dev/null 2>&1; [ $? -eq 1 ] || fail "day 40 should exit 1"
echo "ok  bad input exits 1"
echo "all passed"
