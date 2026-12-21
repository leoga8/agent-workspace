#!/usr/bin/env python3
"""classify-inbox.py - classify the notes in a vault's add/ inbox by their frontmatter tags.

usage: classify-inbox.py [--map FILE] [--type TYPE] [--keys-only] [--check] <vault-root> [note.md ...]

Prints a tab-separated table, one row per note: file, type, destination, missing, status.
  status  ok                     exactly one tag maps to a folder that exists in the vault
          needs-classification   no tag maps, or several do (the type column lists the candidates)
  missing required fields that are absent or empty (only absent with --keys-only)
Without note names it reads every add/*.md. With --type it classifies the given notes as that type.
With --check it exits 4 when any row has missing fields or is not ok.
Exit codes: 0 done, 1 bad input, 3 inbox empty, 4 --check found a problem. Stdlib only.
"""
import re
import sys
from pathlib import Path

DEFAULT_MAP = Path(__file__).resolve().parent.parent / "context" / "classify.tsv"
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-\d{2}")


def die(msg, code=1):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def load_map(path):
    try:
        lines = path.read_text().splitlines()
    except OSError as e:
        die(f"cannot read the map {path}: {e}")
    rows = {}
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            die(f"{path}:{n}: expected 3 tab-separated columns")
        tag, dest, req = (p.strip() for p in parts)
        rows[tag] = (dest, [r.strip() for r in req.split(",") if r.strip()])
    if not rows:
        die(f"{path} has no rows")
    return rows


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
    return [t.lstrip("#") for t in raw]


def is_empty(v):
    return v in ("", [], None)


def row_for(note, fm, vault, mapping, forced, keys_only):
    if forced:
        types = [forced]
    else:
        types = [t for t in tags_of(fm) if t in mapping and (vault / re.sub(r"/?YYYY.*$", "", mapping[t][0])).is_dir()]
    if len(types) != 1:
        return [note, "|".join(types) or "-", "-", "-", "needs-classification"]
    typ = types[0]
    dest, required = mapping[typ]
    missing = []
    if "YYYY" in dest:
        m = DATE_RE.match(str(fm.get("date", "")))
        if m:
            dest = dest.replace("YYYY", m.group(1)).replace("MM", m.group(2))
        else:
            dest = "-"
            missing.append("date")
    for f in required:
        absent = f not in fm
        if (absent if keys_only else absent or is_empty(fm.get(f))) and f not in missing:
            missing.append(f)
    return [note, typ, dest, ",".join(missing) or "-", "ok"]


def main(argv):
    mapfile, forced, keys_only, check, rest = DEFAULT_MAP, None, False, False, []
    it = iter(argv)
    for a in it:
        if a == "--map":
            mapfile = Path(next(it, ""))
        elif a == "--type":
            forced = next(it, "")
        elif a == "--keys-only":
            keys_only = True
        elif a == "--check":
            check = True
        elif a.startswith("--"):
            die(f"unknown option {a}")
        else:
            rest.append(a)
    if not rest:
        die("usage: classify-inbox.py [--map FILE] [--type TYPE] [--keys-only] [--check] <vault-root> [note.md ...]")
    vault = Path(rest[0]).expanduser()
    inbox = vault / "add"
    if not inbox.is_dir():
        die(f"inbox not found at {inbox}")
    mapping = load_map(mapfile)
    if forced is not None and forced not in mapping:
        die(f"unknown type {forced!r}; known: {', '.join(sorted(mapping))}")
    names = rest[1:] or sorted(p.name for p in inbox.glob("*.md"))
    if not names:
        print("inbox is empty")
        return 3
    rows = []
    for name in names:
        path = inbox / name
        if not path.is_file():
            die(f"note not found at {path}")
        rows.append(row_for(name, frontmatter(path.read_text(errors="replace")), vault, mapping, forced, keys_only))
    print("file\ttype\tdestination\tmissing\tstatus")
    for r in rows:
        print("\t".join(r))
    if check and any(r[3] != "-" or r[4] != "ok" for r in rows):
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
