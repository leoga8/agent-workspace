#!/bin/bash
# session-start.sh
# The mechanical part of a database workflow's session start: lists the schema CSVs and whether each has an ERD,
# and names the style query and the default-schemas file in effect.
# Usage: ./session-start.sh [--context DIR] [--require name[,name...]]
#
# DIR defaults to workflows/database/context beside this script's workflow folder.
# Prints a tab-separated table, one row per *-schema.csv (example-* files are skipped):
#   schema  csv  erd      (erd = dbml | md | missing; the .dbml is preferred, the .md is the fallback)
# then two lines starting with "#":
#   # style <path>             query-style.sql, or example-query.sql when there is none
#   # default-schemas <path>   default-schemas.md, or "-" when there is none
# With --require, every named schema must have a CSV and an ERD.
# Exit codes: 0 ok, 1 bad input or no style query, 2 no schema CSVs, 3 a required schema has no CSV or no ERD.

CONTEXT="$(cd "$(dirname "$0")/../.." && pwd)/context"
REQUIRE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --context) CONTEXT="$2"; shift 2 ;;
    --require) REQUIRE="$2"; shift 2 ;;
    *) echo "error: unknown option $1" >&2; echo "usage: ./session-start.sh [--context DIR] [--require name[,name...]]" >&2; exit 1 ;;
  esac
done

if [ ! -d "$CONTEXT" ]; then
  echo "error: context folder not found at $CONTEXT" >&2
  exit 1
fi

if [ -f "$CONTEXT/query-style.sql" ]; then
  STYLE="$CONTEXT/query-style.sql"
elif [ -f "$CONTEXT/example-query.sql" ]; then
  STYLE="$CONTEXT/example-query.sql"
else
  echo "error: no query-style.sql or example-query.sql in $CONTEXT" >&2
  exit 1
fi

erd_of() {
  if [ -f "$CONTEXT/$1-erd.dbml" ]; then echo dbml
  elif [ -f "$CONTEXT/$1-erd.md" ]; then echo md
  else echo missing
  fi
}

names=""
for f in "$CONTEXT"/*-schema.csv; do
  [ -f "$f" ] || continue
  base="$(basename "$f")"
  case "$base" in example-*) continue ;; esac
  names="$names ${base%-schema.csv}"
done

if [ -z "$names" ]; then
  echo "error: no *-schema.csv files in $CONTEXT" >&2
  exit 2
fi

printf 'schema\tcsv\terd\n'
for n in $names; do
  printf '%s\t%s\t%s\n' "$n" "$n-schema.csv" "$(erd_of "$n")"
done
printf '# style %s\n' "$STYLE"
if [ -f "$CONTEXT/default-schemas.md" ]; then
  printf '# default-schemas %s\n' "$CONTEXT/default-schemas.md"
else
  printf '# default-schemas -\n'
fi

if [ -n "$REQUIRE" ]; then
  problems=0
  IFS=',' read -r -a wanted <<< "$REQUIRE"
  for w in "${wanted[@]}"; do
    w="${w// /}"
    [ -n "$w" ] || continue
    if [ ! -f "$CONTEXT/$w-schema.csv" ]; then
      echo "error: no schema CSV named $w-schema.csv" >&2; problems=1
    elif [ "$(erd_of "$w")" = missing ]; then
      echo "error: no ERD for $w (needs $w-erd.dbml or $w-erd.md): run database -> refresh-erd" >&2; problems=1
    fi
  done
  [ "$problems" -eq 0 ] || exit 3
fi
exit 0
