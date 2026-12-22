#!/usr/bin/env python3
"""set-frontmatter.py - read or set one top-level frontmatter property of a note.

usage: set-frontmatter.py --get <note.md> <key>
       set-frontmatter.py <note.md> <key> <value>

--get prints the current value ("" when the key is absent). The other form replaces the value of
<key> inside the frontmatter, or adds the line before the closing "---" when the key is not there.
Every other line is left exactly as it is. After writing, it reads the note back and fails if the
value is not there. Prints "set: <key>: <old> -> <new>".
Exit codes: 0 done, 1 bad input or the note has no frontmatter, 2 the read-back did not match.
Stdlib only.
"""
import re
import sys
from pathlib import Path


def die(msg, code=1):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def locate(lines, key):
    """(index of the closing '---', index of the key line or None) inside the frontmatter."""
    if not lines or lines[0].strip() != "---":
        die("the note has no frontmatter")
    key_re = re.compile(rf"^{re.escape(key)}:(?:\s(.*)|$)")
    found = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return i, found
        if found is None and key_re.match(lines[i]):
            found = i
    die("the frontmatter is never closed")


def value_at(lines, idx, key):
    m = re.match(rf"^{re.escape(key)}:\s*(.*)$", lines[idx])
    return m.group(1).strip().strip("\"'") if m else ""


def main(argv):
    args = list(argv)
    get = bool(args) and args[0] == "--get"
    if get:
        args = args[1:]
    if (get and len(args) != 2) or (not get and len(args) != 3):
        die("usage: set-frontmatter.py --get <note.md> <key>  |  set-frontmatter.py <note.md> <key> <value>")
    note, key = Path(args[0]).expanduser(), args[1]
    if not re.match(r"^[A-Za-z_][\w-]*$", key):
        die(f"invalid key {key!r}")
    if not note.is_file():
        die(f"note not found at {note}")
    text = note.read_text()
    lines = text.split("\n")
    close, idx = locate(lines, key)
    old = value_at(lines, idx, key) if idx is not None else ""
    if get:
        print(old)
        return 0

    value = args[2]
    if "\n" in value or "\r" in value:
        die("the value must be a single line")
    new_line = f"{key}: {value}"
    if idx is not None:
        lines[idx] = new_line
    else:
        lines.insert(close, new_line)
    note.write_text("\n".join(lines))

    lines = note.read_text().split("\n")
    _, idx = locate(lines, key)
    if idx is None or lines[idx] != new_line:
        die(f"read-back failed: {key} is not {value!r} in {note}", 2)
    print(f"set: {key}: {old or '(none)'} -> {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
