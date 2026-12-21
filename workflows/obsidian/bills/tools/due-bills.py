#!/usr/bin/env python3
"""due-bills.py - which bill notes are due for a month, and which of them already exist.

usage: due-bills.py [--vendors FILE] <vault-root> [YYYY-MM]
       due-bills.py --unlisted [--vendors FILE] <vault-root> [YYYY-MM]

The month defaults to the current one. The vendor list is context/vendors.txt beside tools/.

Default mode prints a tab-separated table, one row per bill due that month:
  vendor, date, args, filename, status, near
  date      YYYY-MM-DD: the `day DD` tag, else the 1st
  args      the flags to pass to create-bill-note.sh (--day DD, --yearly, --property "VALUE"), or "-"
  filename  the note's expected name in raw/bills/: "<vendor> - YYYY-MM.md", or "<vendor> - YYYY.md" for yearly
  status    exists   the note with that exact name is in raw/bills/
            similar  no exact note, but a note whose vendor name starts with this vendor's name is
                     (for example "<vendor> 1st half - YYYY-MM.md"); the user decides
            missing  neither
  near      for similar: the near-match notes, joined by "|"; otherwise "-"

--unlisted prints the notes in raw/bills/ for the month and the month before whose vendor is not in
the vendor list, and are not a near match of one either: vendor, filename.

Vendor list format (the comment at the top of vendors.txt is the reference):
  "# Monthly recurring bills" and "# Ad-hoc ..." comment lines start the two sections.
  "Vendor   # tags": the vendor is the text before "#". Monthly vendors are due every month; ad-hoc
  vendors only in the months their tags name. Tags are comma separated: a month name (January or Jan),
  "day DD", "yearly", "property VALUE". Anything in parentheses is a remark and is ignored.
Exit codes: 0 done, 1 bad input. Stdlib only.
"""
import re
import sys
from pathlib import Path

DEFAULT_VENDORS = Path(__file__).resolve().parent.parent / "context" / "vendors.txt"
MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]
MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
NOTE_RE = re.compile(r"^(.+) - (\d{4})-(\d{2})\.md$")


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def month_number(tag):
    t = tag.strip().lower().rstrip(".")
    if len(t) >= 3 and t.isalpha():
        for i, name in enumerate(MONTHS, 1):
            if name.startswith(t) and (t == name or len(t) in (3, 4)):
                return i
    return None


def parse_vendors(path):
    try:
        lines = path.read_text().splitlines()
    except OSError as e:
        die(f"cannot read the vendor list {path}: {e}")
    vendors, section = [], None
    for n, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            low = line.lstrip("# ").lower()
            if low.startswith("monthly"):
                section = "monthly"
            elif low.startswith("ad-hoc") or low.startswith("adhoc"):
                section = "adhoc"
            continue
        if section is None:
            die(f"{path}:{n}: a vendor before any '# Monthly' or '# Ad-hoc' section line")
        name, _, comment = line.partition("#")
        name = name.strip()
        if not name:
            die(f"{path}:{n}: no vendor name")
        comment = re.sub(r"\([^)]*\)", "", comment)
        v = {"name": name, "section": section, "months": set(), "day": None, "yearly": False, "property": None}
        for tag in (t.strip() for t in comment.split(",")):
            if not tag:
                continue
            m = re.match(r"^day\s+(\d{1,2})$", tag, re.I)
            if m:
                v["day"] = int(m.group(1))
                continue
            if tag.lower() == "yearly":
                v["yearly"] = True
                continue
            m = re.match(r"^property\s+(.+)$", tag, re.I)
            if m:
                v["property"] = m.group(1).strip()
                continue
            mo = month_number(tag)
            if mo:
                v["months"].add(mo)
        if v["day"] is not None and not 1 <= v["day"] <= 31:
            die(f"{path}:{n}: day {v['day']} is not between 1 and 31")
        vendors.append(v)
    if not vendors:
        die(f"{path} lists no vendors")
    return vendors


def near_matches(bills, name, year, mon, yearly):
    """Notes for the same month (or year, when yearly) whose vendor part is "<name> <something>"."""
    found = []
    for path in sorted(bills.glob("*.md")):
        if yearly:
            nm = re.match(r"^(.+) - (\d{4})\.md$", path.name)
            ok = nm and int(nm.group(2)) == year
        else:
            nm = NOTE_RE.match(path.name)
            ok = nm and (int(nm.group(2)), int(nm.group(3))) == (year, mon)
        if ok and nm.group(1).casefold().startswith(name.casefold() + " "):
            found.append(path.name)
    return found


def previous(year, month):
    return (year - 1, 12) if month == 1 else (year, month - 1)


def main(argv):
    vendors_file, unlisted, rest = DEFAULT_VENDORS, False, []
    it = iter(argv)
    for a in it:
        if a == "--vendors":
            vendors_file = Path(next(it, ""))
        elif a == "--unlisted":
            unlisted = True
        elif a.startswith("--"):
            die(f"unknown option {a}")
        else:
            rest.append(a)
    if not rest or len(rest) > 2:
        die("usage: due-bills.py [--unlisted] [--vendors FILE] <vault-root> [YYYY-MM]")
    vault = Path(rest[0]).expanduser()
    bills = vault / "raw" / "bills"
    if not bills.is_dir():
        die(f"bills directory not found at {bills}")
    if len(rest) == 2:
        month = rest[1]
    else:
        from datetime import date
        month = date.today().strftime("%Y-%m")
    m = MONTH_RE.match(month)
    if not m:
        die(f"month must be YYYY-MM, got {month!r}")
    year, mon = int(m.group(1)), int(m.group(2))
    vendors = parse_vendors(vendors_file)

    if unlisted:
        wanted = {f"{year:04d}-{mon:02d}", "%04d-%02d" % previous(year, mon)}
        known = [v["name"].casefold() for v in vendors]
        print("vendor\tfilename")
        for path in sorted(bills.glob("*.md")):
            nm = NOTE_RE.match(path.name)
            if not nm or f"{nm.group(2)}-{nm.group(3)}" not in wanted:
                continue
            who = nm.group(1).casefold()
            if who in known or any(who.startswith(k + " ") for k in known):
                continue
            print(f"{nm.group(1)}\t{path.name}")
        return 0

    print("vendor\tdate\targs\tfilename\tstatus\tnear")
    for v in vendors:
        if v["section"] == "adhoc" and mon not in v["months"]:
            continue
        day = v["day"] or 1
        args = []
        if v["day"] is not None:
            args += ["--day", f"{day:02d}"]
        if v["yearly"]:
            args.append("--yearly")
        if v["property"]:
            args += ["--property", f'"{v["property"]}"']
        filename = f"{v['name']} - {year:04d}.md" if v["yearly"] else f"{v['name']} - {year:04d}-{mon:02d}.md"
        near = []
        if (bills / filename).is_file():
            status = "exists"
        else:
            near = near_matches(bills, v["name"], year, mon, v["yearly"])
            status = "similar" if near else "missing"
        print("\t".join([v["name"], f"{year:04d}-{mon:02d}-{day:02d}", " ".join(args) or "-", filename, status, "|".join(near) or "-"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
