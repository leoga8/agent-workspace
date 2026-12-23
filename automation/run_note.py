#!/usr/bin/env python3
"""
run_note.py — Create, check and update today's run note (<vault>/raw/runs/YYYY-MM-DD-run.md).
Stdlib only. A run is not started until `ensure` has printed the note's path.

  run_note.py ensure [--tickets id[=title] ...]   create today's note, or add to it; prints its path
  run_note.py check [--reconciled]                exit 1 if today's note is missing (or not reconciled)
  run_note.py has <id>                            exit 1 if the ticket is not in today's run
  run_note.py mark-reconciled "<N open tickets: counts>"   set reconciled: true and log the line

Exit codes: 0 ok, 1 check failed, 2 bad input (no vault, unknown command).
Use --root <dir> for another copy of the work folder (default ~/code).
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import vault_notes as vn

TEMPLATE = """---
tags:
  - run
date: {date}
planner: {planner}
reconciled: false
---

## tickets

## log
"""

def die(msg, code=2):
    print(f"run_note.py: {msg}", file=sys.stderr)
    sys.exit(code)

def today_path():
    vault = vn.read_vault_path()
    if not vault or not vault.is_dir():
        die("vault_path missing or not a folder in the planner config")
    return vault / "raw/runs" / f"{datetime.now():%Y-%m-%d}-run.md"

def parse_ticket(arg):
    tid, _, title = arg.partition("=")
    tid = tid.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", tid):
        die(f"bad ticket id '{tid}'")
    return tid, title.strip()

def ensure(path, tickets, now=None):
    """Create the note if missing, add ticket ids not yet listed, log one line when anything was added."""
    now = now or datetime.now()
    created = not path.exists()
    if created:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEMPLATE.format(date=f"{now:%Y-%m-%d}", planner=vn.PLANNER))
    text = path.read_text()
    listed = set(vn.parse_run_ids(path))
    new = [(t, title) for t, title in tickets if t not in listed]
    if new:
        lines = "".join(f"- [[{t}]] — {title}\n" if title else f"- [[{t}]]\n" for t, title in new)
        text = re.sub(r"(## tickets\n)(.*?)(?=\n## |\Z)",
                      lambda m: m.group(1) + m.group(2).rstrip("\n") + ("\n" if m.group(2).strip() else "") + lines,
                      text, count=1, flags=re.S)
    if created or new:
        text = text.rstrip("\n") + f"\n- {now:%H:%M} | run started | {vn.PLANNER} | {len(new)} tickets added\n"
    path.write_text(text)
    return created

def is_reconciled(path):
    return vn.read_frontmatter(path).get("reconciled", "").lower() == "true"

def mark_reconciled(path, summary, now=None):
    now = now or datetime.now()
    text = path.read_text()
    if re.search(r"^reconciled:.*$", text, re.M):
        text = re.sub(r"^reconciled:.*$", "reconciled: true", text, count=1, flags=re.M)
    else:   # a note from before this script: add the key to its frontmatter
        text = re.sub(r"\A---\n", "---\nreconciled: true\n", text, count=1)
    text = text.rstrip("\n") + f"\n- {now:%H:%M} | reconciled | {summary}\n"
    path.write_text(text)

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("ensure"); e.add_argument("--tickets", nargs="*", default=[])
    c = sub.add_parser("check"); c.add_argument("--reconciled", action="store_true")
    h = sub.add_parser("has"); h.add_argument("ticket")
    m = sub.add_parser("mark-reconciled"); m.add_argument("summary")
    a = ap.parse_args(argv)
    if a.root:
        vn.configure(a.root)
    path = today_path()
    if a.cmd == "ensure":
        ensure(path, [parse_ticket(t) for t in a.tickets])
        print(path)
    elif a.cmd == "check":
        if not path.exists():
            die(f"no run note for today ({path}); run `run_note.py ensure` first", 1)
        if a.reconciled and not is_reconciled(path):
            die("today's run is not reconciled; do step 0 of the tickets prompt first", 1)
        print(path)
    elif a.cmd == "has":
        tid, _ = parse_ticket(a.ticket)
        if not path.exists():
            die(f"no run note for today ({path}); run `run_note.py ensure` first", 1)
        if tid not in vn.parse_run_ids(path):
            die(f"{tid} is not in today's run", 1)
        print(f"{tid} is in {path}")
    else:
        if not path.exists():
            die(f"no run note for today ({path}); run `run_note.py ensure` first", 1)
        if not a.summary.strip():
            die("summary is empty")
        mark_reconciled(path, a.summary.strip())
        print(path)

if __name__ == "__main__":
    main()
