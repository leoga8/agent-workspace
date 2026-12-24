#!/usr/bin/env python3
"""
due.py — Every open ticket note has a `due:` date (RULES.md, "Due dates"). Stdlib only.

  due.py missing <vault>                          list open tickets with no due date; exit 1 if there are any
  due.py set <ticket note> <YYYY-MM-DD> --how <source|user|default>
                                                  fill an empty `due:` and log it; refuses a note that already has one

Open = status not in done, reported, cancelled, handed_off. `set` writes the date only; where it came from
is the caller's judgment: `source` (the MCP's due date), `user` (they answered), `default` (today, when they
did not answer). Exit codes: 0 ok, 1 tickets missing a due date / refused, 2 bad input.
"""
import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

import vault_notes as vn

HOW = ("source", "user", "default")

def refuse(msg, code=1):
    print(f"due.py: {msg}", file=sys.stderr)
    sys.exit(code)

def missing(vault):
    """Ids of open ticket notes under <vault>/raw/tickets with no due date, sorted."""
    base = Path(vault) / "raw/tickets"
    out = []
    if base.is_dir():
        for d in sorted(base.iterdir()):
            if not (d / f"{d.name}.md").exists():
                continue
            t = vn.read_ticket(Path(vault), d.name)
            if t["status"] not in vn.CLOSED_LOCAL and t["due"] is None:
                out.append(d.name)
    return out

def set_due(text, due, how, now=None):
    """Returns the note text with `due:` filled and a log line. Raises ValueError when it can't."""
    now = now or datetime.now()
    try:
        date.fromisoformat(due)
    except ValueError:
        raise ValueError(f"'{due}' is not a YYYY-MM-DD date")
    if how not in HOW:
        raise ValueError(f"--how must be one of {', '.join(HOW)}")
    fm = re.match(r'---\n.*?\n---\n', text, re.S)
    if not fm:
        raise ValueError("no frontmatter")
    head = fm.group(0)
    if re.search(r'^due:[ \t]*\d{4}-\d{2}-\d{2}', head, re.M):
        raise ValueError("the note already has a due date")
    if re.search(r'^due:.*$', head, re.M):
        head = re.sub(r'^due:.*$', f"due: {due}", head, count=1, flags=re.M)
    else:
        head = head[:-4] + f"due: {due}\n---\n"
    status = re.search(r'^status:[ \t]*(\S*)', head, re.M)
    status = status.group(1) if status else "new"
    text = head + text[fm.end():]
    line = f"- {now:%Y-%m-%d %H:%M} | {status} → {status} | orchestration | due set to {due} ({how})\n"
    if re.search(r'^## log[ \t]*$', text, re.M):
        return text.rstrip("\n") + "\n" + line
    return text.rstrip("\n") + "\n\n## log\n" + line

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("missing"); m.add_argument("vault")
    s = sub.add_parser("set"); s.add_argument("note"); s.add_argument("due"); s.add_argument("--how", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "missing":
        if not (Path(a.vault).expanduser() / "raw/tickets").is_dir():
            refuse("no raw/tickets folder in that vault", 2)
        ids = missing(Path(a.vault).expanduser())
        for i in ids:
            print(i)
        if ids:
            print(f"{len(ids)} open ticket(s) with no due date", file=sys.stderr)
            sys.exit(1)
        return
    path = Path(a.note).expanduser()
    if not path.is_file() or path.name != f"{path.parent.name}.md":
        refuse("expected a ticket note <folder>/<folder>.md", 2)
    try:
        path.write_text(set_due(path.read_text(), a.due, a.how))
    except ValueError as e:
        refuse(str(e))
    print(f"{path.stem}: due {a.due} ({a.how})")

if __name__ == "__main__":
    main()
