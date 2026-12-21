#!/bin/bash
# test-vault-update-tools.sh
# Self-check for vault-drift.py and modified-today.sh on throwaway folders (generic names). Exits non-zero on the first failure.
# Usage: ./test-vault-update-tools.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
DRIFT="$HERE/vault-drift.py"
TODAY="$HERE/modified-today.sh"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
fail() { echo "FAIL: $1"; exit 1; }
tab=$'\t'

# --- a vault whose AGENTS.md matches, then drifts ---
V="$T/vault"; CODE="$T/code"
mkdir -p "$V/add" "$V/hubs" "$V/maps" "$V/raw/tasks" "$V/raw/books" "$V/.obsidian"
touch "$V/me.md" "$V/home.md" "$V/hubs/tasks🧩.md" "$V/hubs/books.md"
mkdir -p "$CODE/workflows/obsidian/alpha/prompts" "$CODE/workflows/obsidian/beta/prompts" "$CODE/workflows/obsidian/gamma/prompts" "$CODE/pipelines/obsidian/prompts"
printf '# alpha\n\n**Used by:** `obsidian` pipeline (alpha option)\n' > "$CODE/workflows/obsidian/alpha/prompts/alpha.md"
printf '# beta\n\n**Used by:** `obsidian` pipeline (beta option)\n' > "$CODE/workflows/obsidian/beta/prompts/beta.md"
printf '# gamma\n\n**Used by:** the orchestrator, as one worker\n' > "$CODE/workflows/obsidian/gamma/prompts/gamma.md"
printf '| 1 | `~/code/workflows/obsidian/alpha/prompts/alpha.md` |\n' > "$CODE/pipelines/obsidian/prompts/obsidian.md"
touch "$CODE/exists.md"

cat > "$V/AGENTS.md" <<'EOF'
# AGENTS.md

## vault structure

```
vault/
├── me.md              — who
├── home.md            — nav
├── add/               — inbox
├── hubs/              — hubs
├── maps/              — maps
├── raw/               — instance notes
│   ├── tasks/         — tasks
│   └── books/         — books
└── src/               — assets
```

Current hubs: `tasks`, `books`.

References: `~/code/exists.md`, `~/code/gone.md`, and `~/code/workflows/<x>/y.md`.
EOF

out="$(python3 -I "$DRIFT" --code-root "$CODE" "$V")" || fail "drift exited $?"
row() { printf '%s\n' "$out" | grep -qxF "$1" || fail "missing row [$1]"; }
norow() { printf '%s\n' "$out" | grep -qF "$1" && fail "unexpected [$1]"; return 0; }
row "tree-missing${tab}src${tab}in the tree, not in the vault"
row "reference-broken${tab}~/code/gone.md${tab}named in AGENTS.md, does not exist"
row "workflow-no-option${tab}workflows/obsidian/beta${tab}says it is used by the obsidian pipeline, no menu entry"
norow "~/code/exists.md"; norow "<x>"; norow "workflows/obsidian/gamma"; norow "workflows/obsidian/alpha"; norow "hub-"
echo "ok  tree-missing, broken reference, workflow without a menu entry, placeholders and non-pipeline workflows ignored"

mkdir "$V/raw/extra"; mkdir "$V/stray"; touch "$V/hubs/loose.md"; rm "$V/hubs/books.md"
out="$(python3 -I "$DRIFT" --code-root "$CODE" "$V")"
row "tree-undocumented${tab}stray${tab}in the vault, not in the tree"
row "tree-undocumented${tab}raw/extra${tab}in the vault, not in the tree"
row "hub-undocumented${tab}loose.md${tab}in hubs/, not on the Current hubs line"
row "hub-missing${tab}books${tab}on the Current hubs line, not in hubs/"
norow ".obsidian"; norow "tasks🧩"
echo "ok  undocumented folders, hubs compared without emoji"

# --check and the clean case
python3 -I "$DRIFT" --check --code-root "$CODE" "$V" >/dev/null; [ $? -eq 4 ] || fail "--check should exit 4 on drift"
C="$T/clean"; mkdir -p "$C/add" "$C/raw/tasks" "$C/hubs"; touch "$C/me.md" "$C/hubs/tasks.md"
cat > "$C/AGENTS.md" <<'EOF'
## vault structure

```
vault/
├── me.md
├── AGENTS.md
├── add/
├── hubs/
└── raw/
    └── tasks/
```

Current hubs: `tasks`.
EOF
python3 -I "$DRIFT" --check --code-root "$T/nocode" "$C" | grep -q "^pipeline-missing" || fail "a missing pipeline should be reported"
CC="$T/clean-code"; mkdir -p "$CC/pipelines/obsidian/prompts"; touch "$CC/pipelines/obsidian/prompts/obsidian.md"
python3 -I "$DRIFT" --check --code-root "$CC" "$C" | grep -qF "ok${tab}-${tab}no drift" || fail "a matching vault should print the ok row"
python3 -I "$DRIFT" --check --code-root "$CC" "$C" >/dev/null || fail "a matching vault should exit 0 with --check"
echo "ok  --check exits 4 on drift, 0 and an ok row when clean, a missing pipeline is reported"

# bad input
python3 -I "$DRIFT" "$T/none" >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing vault should exit 1"
mkdir "$T/bare"; python3 -I "$DRIFT" "$T/bare" >/dev/null 2>&1; [ $? -eq 1 ] || fail "no AGENTS.md should exit 1"
mkdir "$T/notree"; echo "# x" > "$T/notree/AGENTS.md"; python3 -I "$DRIFT" "$T/notree" >/dev/null 2>&1; [ $? -eq 1 ] || fail "no tree should exit 1"
echo "ok  bad input exits 1"

# --- modified-today.sh ---
M="$T/m"; mkdir -p "$M/raw" "$M/.obsidian" "$M/.git"
touch -t 202001010000 "$M/old.md"
touch "$M/raw/new.md" "$M/.obsidian/cfg.json" "$M/.git/x" "$M/.DS_Store"
[ "$("$TODAY" "$M")" = "raw/new.md" ] || fail "only raw/new.md should be listed, got [$("$TODAY" "$M")]"
rm "$M/raw/new.md"
[ "$("$TODAY" "$M")" = "none" ] || fail "nothing modified today should print none"
"$TODAY" "$T/nope" >/dev/null 2>&1; [ $? -eq 1 ] || fail "missing vault should exit 1"
echo "ok  modified-today.sh"
echo "all passed"
