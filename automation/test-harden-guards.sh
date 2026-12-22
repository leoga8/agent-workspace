#!/bin/bash
# test-harden-guards.sh
# Self-check for two guards in harden.py, on a throwaway workspace and vault (generic names):
#   - a vault path that is not an existing folder is refused, and nothing is created under it
#   - apply allows a vault template path (raw/templates/...) but still refuses links to the framework's
#     templates/ or automation/ folders
# Exits non-zero on the first failure.
# Usage: ./test-harden-guards.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
H="$HERE/harden.py"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
fail() { echo "FAIL: $1"; exit 1; }

ROOT="$T/root"; VAULT="$T/vault"; STAGE="$VAULT/raw/harden/2026-01-01"
mkdir -p "$STAGE" "$VAULT/raw"

# --- a missing vault is refused, and nothing is created ---
MISSING="$T/not/a/vault"
python3 -I "$H" --root "$ROOT" --vault "$MISSING" stage >/dev/null 2>"$T/err"; rc=$?
[ "$rc" -eq 1 ] || fail "stage on a missing vault should exit 1, got $rc"
grep -q "not an existing folder" "$T/err" || fail "the refusal should say why"
[ ! -e "$T/not" ] || fail "nothing may be created under a missing vault"
python3 -I "$H" --root "$ROOT" --vault "$MISSING" backlog list >/dev/null 2>&1; [ $? -eq 1 ] || fail "backlog on a missing vault should exit 1"
[ ! -e "$T/not" ] || fail "the backlog may not create folders either"
echo "ok  a missing vault is refused and nothing is created"

# --- an existing vault works ---
python3 -I "$H" --root "$ROOT" --vault "$VAULT" stage >/dev/null || fail "stage on an existing vault should work"
echo "ok  an existing vault works"

# --- the apply guard ---
mk_workflow() {  # name  extra-line-for-the-staged-file
  local dir="$ROOT/workflows/demo/$1/prompts"
  mkdir -p "$dir"
  printf '# %s\n\n> d\n\n**Used by:** x\n\n---\n\n## steps\n\n- old prose\n' "$1" > "$dir/$1.md"
  cat > "$STAGE/workflows--demo--$1.md" <<EOF
---
hardened: 2026-01-01
determinism: 1/1
---

# $1

> d

**Used by:** x

---

## steps

### 1. check
- kind: run
- do: \`true\` — $2
- expect: exit 0
- on_fail: stop — report
EOF
}
mk_workflow vaultpath 'the note is created from the vault note in raw/templates/daily.md'
mk_workflow frameworktpl 'see ~/code/templates/workflow-script.md'
mk_workflow frameworkauto 'run ~/code/automation/harden.py'

for n in vaultpath frameworktpl frameworkauto; do
  python3 -I "$HERE/preflight.py" workflow "$STAGE/workflows--demo--$n.md" | head -1 | grep -q '^preflight: pass' || fail "the fixture $n should pass the lint"
done

out="$(python3 -I "$H" --root "$ROOT" --vault "$VAULT" apply "$STAGE" workflows/demo/vaultpath/prompts/vaultpath.md 2>&1)" || fail "apply of a vault template path should work: $out"
printf '%s\n' "$out" | grep -q '^applied:' || fail "the vault template path should be applied: $out"
echo "ok  a vault template path (raw/templates/...) is allowed"

out="$(python3 -I "$H" --root "$ROOT" --vault "$VAULT" apply "$STAGE" workflows/demo/frameworktpl/prompts/frameworktpl.md 2>&1)"; rc=$?
[ "$rc" -ne 0 ] && printf '%s\n' "$out" | grep -q '^refused:.*templates/' || fail "a link to the framework templates/ must be refused: $out"
grep -q 'old prose' "$ROOT/workflows/demo/frameworktpl/prompts/frameworktpl.md" || fail "a refused file must stay as it was"
echo "ok  a link to the framework templates/ is still refused"

out="$(python3 -I "$H" --root "$ROOT" --vault "$VAULT" apply "$STAGE" workflows/demo/frameworkauto/prompts/frameworkauto.md 2>&1)"; rc=$?
[ "$rc" -ne 0 ] && printf '%s\n' "$out" | grep -q '^refused:.*automation/' || fail "a link to the framework automation/ must be refused: $out"
echo "ok  a link to the framework automation/ is still refused"
echo "all passed"
