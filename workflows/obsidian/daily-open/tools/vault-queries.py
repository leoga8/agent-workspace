#!/usr/bin/env python3
"""vault-queries.py - the lists the daily-open routine reads from a vault's notes. Read-only.

usage: vault-queries.py overdue <vault-root> [--today YYYY-MM-DD]
       vault-queries.py delta   <vault-root> [--today YYYY-MM-DD]
       vault-queries.py tickets <vault-root>

Each prints a tab-separated table with a header row; no rows means nothing to report.
  overdue  active tasks and projects whose due date is before today: note, path, type, due, days_overdue
           (most overdue first). "active" = tag task or project and status active.
  delta    active projects (the "active" list on home.md: tag project, status active) that do NOT show in
           the due part of today's daily note, which lists active tasks and projects due today or earlier:
           so the ones with no due date or a due date after today: note, path, type, due ("none" when empty).
  tickets  ticket notes, raw/tickets/<id>/<id>.md tagged ticket, whose status is not done, reported,
           cancelled or handed_off: ticket, path, status, due ("none" when empty), planner ("-" when empty).
The due date is the date part of YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS. Notes in raw/templates and hidden
folders are skipped. Exit codes: 0 done, 1 bad input. Stdlib only.
"""
import re
import sys
from datetime import date
from pathlib import Path

DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
CLOSED = {"done", "reported", "cancelled", "canceled", "handed_off"}


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def frontmatter(text):
    """Top-level keys of the YAML frontmatter as {key: str or list}. Not a full YAML parser."""
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                out[key] = [v.strip().strip("\"'") for v in val[1:-1].split(",") if v.strip()]
            else:
                out[key] = val.strip("\"'")
            continue
        m = re.match(r"^\s*-\s*(.*)$", line)
        if m and key is not None:
            if not isinstance(out.get(key), list):
                out[key] = [] if out.get(key, "") == "" else [out[key]]
            out[key].append(m.group(1).strip().strip("\"'"))
    return out


def tags_of(fm):
    raw = fm.get("tags", fm.get("tag", []))
    if isinstance(raw, str):
        raw = [t for t in re.split(r"[,\s]+", raw) if t]
    return {t.lstrip("#") for t in raw}


def due_of(fm):
    m = DATE_RE.match(str(fm.get("due", "")))
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def notes(vault):
    """(relative path, frontmatter) of every note, skipping hidden folders and raw/templates."""
    for p in sorted(vault.rglob("*.md")):
        rel = p.relative_to(vault)
        if any(part.startswith(".") for part in rel.parts) or rel.parts[:2] == ("raw", "templates"):
            continue
        try:
            head = p.read_text(errors="replace")[:6000]
        except OSError:
            continue
        yield rel, frontmatter(head)


def kind(tags):
    return "project" if "project" in tags else "task" if "task" in tags else None


def is_active(fm):
    return str(fm.get("status", "")).strip().lower() == "active"


def sort_key(due, name):
    return (due or date.max, name)


def main(argv):
    args = list(argv)
    if len(args) < 2 or args[0] not in ("overdue", "delta", "tickets"):
        die("usage: vault-queries.py overdue|delta|tickets <vault-root> [--today YYYY-MM-DD]")
    cmd, today, rest = args[0], date.today(), []
    it = iter(args[1:])
    for a in it:
        if a == "--today":
            m = DATE_RE.match(next(it, ""))
            if not m:
                die("--today needs YYYY-MM-DD")
            today = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        elif a.startswith("--"):
            die(f"unknown option {a}")
        else:
            rest.append(a)
    if len(rest) != 1:
        die("usage: vault-queries.py overdue|delta|tickets <vault-root> [--today YYYY-MM-DD]")
    vault = Path(rest[0]).expanduser()
    if not vault.is_dir():
        die(f"vault not found at {vault}")

    rows = []
    if cmd == "overdue":
        print("note\tpath\ttype\tdue\tdays_overdue")
        for rel, fm in notes(vault):
            k, due = kind(tags_of(fm)), due_of(fm)
            if k and is_active(fm) and due and due < today:
                rows.append((due, rel.stem, f"{rel.stem}\t{rel}\t{k}\t{due.isoformat()}\t{(today - due).days}"))
        for _, _, line in sorted(rows, key=lambda r: (r[0], r[1])):
            print(line)
    elif cmd == "delta":
        print("note\tpath\ttype\tdue")
        for rel, fm in notes(vault):
            tags, due = tags_of(fm), due_of(fm)
            if "project" in tags and is_active(fm) and not (due and due <= today):
                rows.append((due, rel.stem, f"{rel.stem}\t{rel}\tproject\t{due.isoformat() if due else 'none'}"))
        for _, _, line in sorted(rows, key=lambda r: sort_key(r[0], r[1])):
            print(line)
    else:
        print("ticket\tpath\tstatus\tdue\tplanner")
        for rel, fm in notes(vault):
            parts = rel.parts
            if len(parts) == 4 and parts[:2] == ("raw", "tickets") and rel.stem == parts[2] and "ticket" in tags_of(fm):
                status = str(fm.get("status", "")).strip()
                if status and status.lower() not in CLOSED:
                    due = due_of(fm)
                    planner = str(fm.get("planner", "")).strip() or "-"
                    rows.append((due, rel.stem, f"{rel.stem}\t{rel}\t{status}\t{due.isoformat() if due else 'none'}\t{planner}"))
        for _, _, line in sorted(rows, key=lambda r: sort_key(r[0], r[1])):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
