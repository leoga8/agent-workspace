#!/bin/bash
# modified-today.sh
# Lists the files in a vault that were modified today, relative to the vault root.
# Skips .obsidian, .git, .claude and .DS_Store. Prints "none" when there are no such files.
# Usage: ./modified-today.sh <vault-root>

VAULT="${1:-.}"

if [ ! -d "$VAULT" ]; then
  echo "error: vault not found at $VAULT" >&2
  exit 1
fi

TODAY="$(date +%Y-%m-%d)"
found="$(find "$VAULT" -type f -newermt "$TODAY" \
  -not -path '*/.obsidian/*' -not -path '*/.git/*' -not -path '*/.claude/*' -not -name '.DS_Store' \
  | sed "s|^$VAULT/||" | sort)"

if [ -z "$found" ]; then
  echo "none"
else
  printf '%s\n' "$found"
fi
