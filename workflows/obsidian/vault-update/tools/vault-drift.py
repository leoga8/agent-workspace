#!/usr/bin/env python3
"""vault-drift.py - what in a vault's AGENTS.md no longer matches the vault or ~/code. Read-only.

usage: vault-drift.py [--code-root DIR] [--domain NAME] [--check] <vault-root>

Prints a tab-separated table: check, item, detail. One row per difference, or a single "ok" row.
  tree-undocumented   a file or folder in the vault that the "vault structure" tree does not list
  tree-missing        something the tree lists that is not in the vault
  hub-undocumented    a file in hubs/ that the "Current hubs" line does not list
  hub-missing         a hub on that line with no file in hubs/
  reference-broken    a ~/code/... path named in AGENTS.md that does not exist
  workflow-no-option  a workflow in workflows/<domain>/ that says it is used by the <domain> pipeline
                      but has no entry in that pipeline's menu
The tree is the first fenced block after "## vault structure". Hidden entries (starting with ".") are ignored.
Hub names are compared without emoji or punctuation. --domain defaults to obsidian, --code-root to ~/code.
With --check it exits 4 when any difference is found. Exit codes: 0 done, 1 bad input, 4 differences (--check).
Stdlib only.
"""
import re
import sys
from pathlib import Path

LINE = re.compile(r"^((?:│   |    )*)[├└]── (\S+)")


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def tree_entries(text):
    """(root names, {dir: child names}) from the fenced tree after '## vault structure'."""
    m = re.search(r"^## vault structure\s*$", text, re.M)
    if not m:
        die("AGENTS.md has no '## vault structure' section")
    block = re.search(r"```[^\n]*\n(.*?)```", text[m.end():], re.S)
    if not block:
        die("no fenced tree under '## vault structure'")
    root, children, parent = set(), {}, None
    for line in block.group(1).splitlines():
        lm = LINE.match(line)
        if not lm:
            continue
        depth, name = len(lm.group(1)) // 4, lm.group(2).rstrip("/")
        if depth == 0:
            root.add(name)
            parent = name
        elif depth == 1 and parent:
            children.setdefault(parent, set()).add(name)
    if not root:
        die("the tree under '## vault structure' has no entries")
    return root, children


def clean(name):
    return re.sub(r"[^A-Za-z0-9 _-]+", "", name).strip().casefold()


def main(argv):
    code_root, domain, check, rest = Path("~/code").expanduser(), "obsidian", False, []
    it = iter(argv)
    for a in it:
        if a == "--code-root":
            code_root = Path(next(it, "")).expanduser()
        elif a == "--domain":
            domain = next(it, "")
        elif a == "--check":
            check = True
        elif a.startswith("--"):
            die(f"unknown option {a}")
        else:
            rest.append(a)
    if len(rest) != 1:
        die("usage: vault-drift.py [--code-root DIR] [--domain NAME] [--check] <vault-root>")
    vault = Path(rest[0]).expanduser()
    agents = vault / "AGENTS.md"
    if not agents.is_file():
        die(f"AGENTS.md not found at {agents}")
    text = agents.read_text()
    rows = []

    root, children = tree_entries(text)
    actual_root = {p.name for p in vault.iterdir() if not p.name.startswith(".")}
    rows += [("tree-undocumented", n, "in the vault, not in the tree") for n in sorted(actual_root - root)]
    rows += [("tree-missing", n, "in the tree, not in the vault") for n in sorted(root - actual_root)]
    for parent, names in sorted(children.items()):
        folder = vault / parent
        if not folder.is_dir():
            continue
        actual = {p.name for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")}
        rows += [("tree-undocumented", f"{parent}/{n}", "in the vault, not in the tree") for n in sorted(actual - names)]
        rows += [("tree-missing", f"{parent}/{n}", "in the tree, not in the vault") for n in sorted(names - actual)]

    line = re.search(r"Current hubs:\s*(.+)", text)
    hubs_dir = vault / "hubs"
    if line and hubs_dir.is_dir():
        listed = {clean(h): h for h in re.findall(r"`([^`]+)`", line.group(1))}
        files = {clean(p.stem): p.name for p in hubs_dir.glob("*.md")}
        rows += [("hub-undocumented", files[k], "in hubs/, not on the Current hubs line") for k in sorted(set(files) - set(listed))]
        rows += [("hub-missing", listed[k], "on the Current hubs line, not in hubs/") for k in sorted(set(listed) - set(files))]
    elif not line:
        rows.append(("hubs-line-missing", "-", "AGENTS.md has no 'Current hubs:' line"))

    for ref in sorted(set(re.findall(r"~/code/[^\s`'\")|\]]*", text))):
        ref = ref.rstrip(".,;:")
        if "<" in ref or "*" in ref:
            continue
        if not (code_root / ref[len("~/code/"):]).exists():
            rows.append(("reference-broken", ref, "named in AGENTS.md, does not exist"))

    pipeline = code_root / "pipelines" / domain / "prompts" / f"{domain}.md"
    if pipeline.is_file():
        menu = pipeline.read_text()
        for prompt in sorted((code_root / "workflows" / domain).glob("*/prompts/*.md")):
            name = prompt.parent.parent.name
            used_by = re.search(r"\*\*Used by:\*\*(.*)", prompt.read_text())
            if used_by and f"`{domain}` pipeline" in used_by.group(1) and f"workflows/{domain}/{name}/" not in menu:
                rows.append(("workflow-no-option", f"workflows/{domain}/{name}", f"says it is used by the {domain} pipeline, no menu entry"))
    else:
        rows.append(("pipeline-missing", str(pipeline), "cannot check workflows against a menu"))

    print("check\titem\tdetail")
    if rows:
        for r in rows:
            print("\t".join(r))
    else:
        print("ok\t-\tno drift")
    return 4 if check and rows else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
