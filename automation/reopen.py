#!/usr/bin/env python3
"""
reopen.py — Reopen a closed ticket note (orchestration/state-machine.md, "reopening a closed ticket").
Stdlib only.

  reopen.py <ticket note> --why "<reason>" [--external-status <state>]

Allowed from: done, reported, cancelled, handed_off. Anything else is refused (exit 1).
It sets `status: planned` and removes `needs_human: true`, sets `external_status` when given, moves the
note's `## plan` to `## history` (as `### plan until YYYY-MM-DD (reopened from <status>)`, so the
calibration score line is not read again), leaves `## plan` empty for the planner, and appends the log line
`- YYYY-MM-DD HH:MM | <from> → planned | user | reopened: <why>`. Drafts and outputs stay as they are.
Exit codes: 0 done, 1 refused, 2 bad input.
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

REOPENABLE = ("done", "reported", "cancelled", "handed_off")

def refuse(msg, code=1):
    print(f"reopen.py: {msg}", file=sys.stderr)
    sys.exit(code)

def get_section(text, name):
    m = re.search(rf'^## {name}[ \t]*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    return m

def reopen(text, why, external_status=None, now=None):
    """Returns (new text, old status). Raises ValueError when the note can't be reopened."""
    now = now or datetime.now()
    m = re.search(r'^status:[ \t]*(\S*)[ \t]*$', text, re.M)
    if not m:
        raise ValueError("no status line in the frontmatter")
    old = m.group(1)
    if old not in REOPENABLE:
        raise ValueError(f"status is '{old}'; only {', '.join(REOPENABLE)} can be reopened")
    why = " ".join(why.split())
    if not why:
        raise ValueError("a reason is required")

    text = text[:m.start()] + "status: planned" + text[m.end():]
    text = re.sub(r'^needs_human:[ \t]*true[ \t]*\n', "", text, count=1, flags=re.M | re.I)
    if external_status is not None:
        if re.search(r'^external_status:.*$', text, re.M):
            text = re.sub(r'^external_status:.*$', f"external_status: {external_status}", text, count=1, flags=re.M)
        else:
            text = re.sub(r'^status: planned$', f"status: planned\nexternal_status: {external_status}", text, count=1, flags=re.M)

    # old plan → ## history, ## plan left empty
    plan = get_section(text, "plan")
    if plan and plan.group(1).strip():
        block = f"### plan until {now:%Y-%m-%d} (reopened from {old})\n\n{plan.group(1).strip()}\n"
        text = text[:plan.start(1)] + "\n" + text[plan.end(1):]
        hist = get_section(text, "history")
        if hist:
            text = text[:hist.end(1)].rstrip("\n") + "\n\n" + block + "\n" + text[hist.end(1):].lstrip("\n")
        else:
            log = re.search(r'^## log[ \t]*$', text, re.M)
            new = f"## history\n\n{block}\n"
            text = text[:log.start()] + new + text[log.start():] if log else text.rstrip("\n") + "\n\n" + new

    line = f"- {now:%Y-%m-%d %H:%M} | {old} → planned | user | reopened: {why}\n"
    if re.search(r'^## log[ \t]*$', text, re.M):
        text = text.rstrip("\n") + "\n" + line
    else:
        text = text.rstrip("\n") + "\n\n## log\n" + line
    return text, old

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("note")
    ap.add_argument("--why", required=True)
    ap.add_argument("--external-status")
    a = ap.parse_args(argv)
    path = Path(a.note).expanduser()
    if not path.is_file() or path.name != f"{path.parent.name}.md":
        refuse("expected a ticket note <folder>/<folder>.md", 2)
    try:
        text, old = reopen(path.read_text(), a.why, a.external_status)
    except ValueError as e:
        refuse(str(e))
    path.write_text(text)
    print(f"{path.stem}: {old} → planned")

if __name__ == "__main__":
    main()
