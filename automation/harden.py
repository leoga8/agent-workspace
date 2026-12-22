#!/usr/bin/env python3
"""
harden.py — The deterministic parts of workflows/meta/harden: scope, staging, triage, apply and the backlog. Stdlib only.

  harden.py scope [all|<domain>|<path>]     candidates, as a table (path, staging name, hardened, changed, uses, tracked, shared)
  harden.py stage                            create and print today's staging folder
  harden.py triage <staging dir>             group the staged conversions: ready / needs answers / poor fit (also writes triage.md)
  harden.py apply <staging dir> <path>...    copy approved conversions over their originals (refuses what may not be applied)
  harden.py backlog list
  harden.py backlog add <path> [--question "<step> — <q>"]... [--hit "<line>"] [--staged <file>] [--poor-fit]
  harden.py backlog answer <path> <n> "<answer>"
  harden.py backlog remove <path>

Paths are relative to the work folder (--root, default ~/code). The vault comes from the planner config
(--vault overrides); without one, <root>/harden/ holds the staging folders and the backlog.
Exit code: 0 ok, 1 refused, 2 unreadable.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight as pf     # noqa: E402
import vault_notes as vn   # noqa: E402

POOR_FIT = "poor fit — skip unless asked"

# ── places ───────────────────────────────────────────────────────────────────

def base_dir(args):
    """The vault, or <root>/harden when there is none. A vault that is not an existing folder is refused."""
    if args.vault:
        vault = Path(args.vault).expanduser()
    else:
        vn.configure(args.root)
        vault = vn.read_vault_path()
    if vault is None:
        return Path(args.root).expanduser() / "harden"
    if not vault.is_dir():
        sys.exit(f"error: the vault {vault} is not an existing folder "
                 "(check vault_path in the planner config, or pass --vault)")
    return vault

def backlog_path(args):
    b = base_dir(args)
    return b / vn.BACKLOG_FILE if b.name != "harden" else b / "harden-backlog.md"

def staging_root(args):
    b = base_dir(args)
    return b / "raw/harden" if b.name != "harden" else b

def staging_name(rel):
    """workflows/database/query/prompts/query.md → workflows--database--query (a repeated last part is dropped)."""
    parts = [x for x in rel.removesuffix(".md").split("/") if x != "prompts"]
    if len(parts) > 1 and parts[-1] == parts[-2]:
        parts.pop()
    return "--".join(parts)

def tracked(root, rel):
    return subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", rel],
                          capture_output=True).returncode == 0

def work_laptop(root):
    """The work laptop has the shared-repo sync and no WORK-LAPTOP-CHANGES.md (that file marks the personal laptop)."""
    return (root / "workflows/meta/sync-shared-repo").is_dir() and not (root / "WORK-LAPTOP-CHANGES.md").exists()

def shared_domains(root):
    """Domains the shared-repo sync copies: `domains` in the job planner's config.example.md."""
    planner = vn.read_settings(root).get("PLANNER", "work")
    try:
        text = (root / f"planner/{planner}/config.example.md").read_text()
    except OSError:
        return set()
    m = re.search(r'\*\*domains:\*\*\s*(.+)', text)
    return {d.strip() for d in m.group(1).split(",")} if m else set()

def domain_of(rel):
    parts = rel.split("/")
    return parts[1] if len(parts) > 1 else ""

def changed_on(root, rel):
    if tracked(root, rel):
        r = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%cs", "--", rel], capture_output=True, text=True)
        uncommitted = subprocess.run(["git", "-C", str(root), "diff", "--quiet", "--", rel]).returncode != 0
        if r.stdout.strip() and not uncommitted:
            return r.stdout.strip()
    return datetime.fromtimestamp(os.path.getmtime(root / rel)).date().isoformat()

# ── backlog file ─────────────────────────────────────────────────────────────

def read_backlog(path):
    """{rel: [lines]} keeping order; the file's preamble under key ''."""
    out = {"": []}
    key = ""
    if path.exists():
        for line in path.read_text().splitlines():
            m = re.match(r'^## (.+)$', line)
            if m:
                key = m.group(1).strip()
                out[key] = []
            else:
                out[key].append(line)
    for body in out.values():
        while body and not body[-1].strip():
            body.pop()
    if not out[""]:
        out[""] = ["# harden backlog", "", "> Workflows waiting on answers, and run hits, for workflows/meta/harden. Written by automation/harden.py.", ""]
    return out

def write_backlog(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = list(data[""]) + [""]
    for key, body in data.items():
        if key:
            while body and not body[-1].strip():
                body.pop()
            lines += [f"## {key}", *body, ""]
    path.write_text("\n".join(lines).rstrip("\n") + "\n")

# ── scope ────────────────────────────────────────────────────────────────────

def candidates(root, scope):
    if scope not in ("all", "") and (root / scope).is_file():
        return [scope], True
    files = list(root.glob("workflows/*/*/prompts/*.md")) + list(root.glob("pipelines/**/prompts/*.md"))
    rels = sorted({str(f.relative_to(root)) for f in files})
    rels = [r for r in rels if domain_of(r) != "meta" and "/templates/" not in r]
    if scope not in ("all", ""):
        rels = [r for r in rels if domain_of(r) == scope]
    return rels, False

def cmd_scope(args):
    root = Path(args.root).expanduser()
    rels, explicit = candidates(root, args.scope)
    if not rels:
        print(f"refused: nothing matches {args.scope!r}"); return 1
    backlog = read_backlog(backlog_path(args))
    calib = vn.read_calibration(base_dir(args))
    shared = shared_domains(root)
    rows, skipped = [], {"hardened": 0, "poor fit": 0}
    for rel in rels:
        fm = pf.frontmatter((root / rel).read_text(errors="replace"))
        hd, ch = fm.get("hardened", ""), changed_on(root, rel)
        if not explicit and hd and ch <= hd:
            skipped["hardened"] += 1; continue
        if not explicit and any(POOR_FIT in l for l in backlog.get(rel, [])):
            skipped["poor fit"] += 1; continue
        stems = {Path(rel).stem, Path(rel).parent.parent.name}
        uses = sum(1 for r in calib if stems & set(re.split(r'[/+]', r.get("target", ""))))
        rows.append((rel, staging_name(rel), hd or "—", ch, uses,
                     "y" if tracked(root, rel) else "n", "y" if domain_of(rel) in shared else "n"))
    rows.sort(key=lambda r: (-r[4], r[0]))
    print("| # | path | staging name | hardened | changed | uses | tracked | shared |")
    print("|---|------|--------------|----------|---------|------|---------|--------|")
    for i, r in enumerate(rows, 1):
        print(f"| {i} | {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |")
    print(f"candidates: {len(rows)} (skipped: {skipped['hardened']} hardened and unchanged, {skipped['poor fit']} poor fit)")
    if any(r[6] == "y" for r in rows):
        print("shared = y: the shared-repo sync copies this file to teammates")
    return 0

def cmd_stage(args):
    d = staging_root(args) / date.today().isoformat()
    d.mkdir(parents=True, exist_ok=True)
    print(d)
    return 0

# ── triage ───────────────────────────────────────────────────────────────────

def read_result(path):
    text = path.read_text(errors="replace")
    def field(k):
        m = re.search(rf'^{k}:\s*(.*)$', text, re.M)
        return m.group(1).strip() if m else ""
    qs = []
    m = re.search(r'^open questions:[ \t]*(.*)\n((?:(?!^[a-z ]+:\s).*\n?)*)', text, re.M)
    if m:
        first = m.group(1).strip()
        if first and first.lower() not in ("none", "—", "-"):
            qs.append(first.lstrip("-• ").strip())
        qs += [l.strip().lstrip("-• ").strip() for l in m.group(2).splitlines()
               if l.strip() and not l.startswith("learnings:")]
    return {"source": field("source"), "fit": field("fit").split()[0] if field("fit") else "",
            "determinism": field("determinism"), "meaning": field("meaning changed"), "questions": qs}

def triage(root, staging):
    groups = {"ready": [], "needs answers": [], "poor fit": []}
    shared = shared_domains(root)
    for rf in sorted(staging.glob("*.result.md")):
        r = read_result(rf)
        staged = rf.with_name(rf.name.removesuffix(".result.md") + ".md")
        rel = r["source"]
        problems = ["no staged file"] if not staged.exists() else pf.lint_workflow(staged)[0]
        problems = [p for p in problems if "<open question" not in p]
        if r["fit"] == "poor" or r["meaning"].lower().startswith("yes"):
            g = "poor fit"
        elif r["fit"] == "ready" and not r["questions"] and not problems and r["meaning"].lower().startswith("no"):
            g = "ready"
        else:
            g = "needs answers"
        groups[g].append({"path": rel or staged.name, "staged": staged, "det": r["determinism"] or "—",
                          "questions": r["questions"], "problems": problems,
                          "tracked": "y" if rel and tracked(root, rel) else "n",
                          "shared": "y" if domain_of(rel) in shared else "n"})
    return groups

def cmd_triage(args):
    root, staging = Path(args.root).expanduser(), Path(args.staging).expanduser()
    if not staging.is_dir():
        print(f"refused: {staging} is not a folder"); return 1
    groups = triage(root, staging)
    out = ["| group | path | determinism | open questions | lint | tracked | shared |",
           "|-------|------|-------------|----------------|------|---------|--------|"]
    for g, items in groups.items():
        for it in items:
            lint = "pass" if not it["problems"] else "; ".join(it["problems"])[:120]
            out.append(f"| {g} | {it['path']} | {it['det']} | {len(it['questions'])} | {lint} | {it['tracked']} | {it['shared']} |")
    for g, items in groups.items():
        for it in items:
            for i, q in enumerate(it["questions"], 1):
                out.append(f"- {it['path']} q{i}: {q}")
    out.append("counts: " + ", ".join(f"{g} {len(v)}" for g, v in groups.items()))
    (staging / "triage.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0

# ── apply ────────────────────────────────────────────────────────────────────

def cmd_apply(args):
    root, staging = Path(args.root).expanduser(), Path(args.staging).expanduser()
    bpath = backlog_path(args)
    data = read_backlog(bpath)
    status = 0
    for rel in args.paths:
        staged = staging / f"{staging_name(rel)}.md"
        if not staged.exists():
            print(f"refused: {rel} — no staged file {staged.name}"); status = 1; continue
        text = staged.read_text()
        problems = pf.lint_workflow(staged)[0]
        if problems:
            print(f"refused: {rel} — lint: {'; '.join(problems)}"); status = 1; continue
        if re.search(r"<open question \d+>", text):
            print(f"refused: {rel} — still has open questions"); status = 1; continue
        if re.search(r'(?<!raw/)templates/|automation/', text):
            print(f"refused: {rel} — links to templates/ or automation/ (must stand on its own)"); status = 1; continue
        if tracked(root, rel) and work_laptop(root):
            print(f"refused: {rel} — tracked file on the work laptop: give a paste-ready prompt instead"); status = 1; continue
        (root / rel).write_text(text)
        data.pop(rel, None)
        print(f"applied: {rel}" + (" (tracked: commit and push it)" if tracked(root, rel) else ""))
    write_backlog(bpath, data)
    return status

# ── backlog ──────────────────────────────────────────────────────────────────

def cmd_backlog(args):
    path = backlog_path(args)
    data = read_backlog(path)
    if args.action == "list":
        items = [(k, v) for k, v in data.items() if k]
        if not items:
            print("backlog: empty"); return 0
        for k, body in items:
            open_q = [l for l in body if re.match(r'^- \[ \]', l)]
            done_q = [l for l in body if re.match(r'^- \[x\]', l)]
            hits = [l for l in body if re.match(r'^- \d{4}-\d{2}-\d{2} ', l)]
            poor = any(POOR_FIT in l for l in body)
            state = "poor fit" if poor else "ready to re-convert" if done_q and not open_q else \
                    f"{len(open_q)} open" if open_q else "run hits only"
            print(f"## {k} — {state}")
            n = 0
            for l in body:
                if re.match(r'^- \[[ x]\]', l):
                    n += 1
                    print(f"  q{n}: {l[6:]}")
                elif l.strip().startswith("- answer:"):
                    print(f"      {l.strip()}")
            for h in hits:
                print(f"  hit: {h[2:]}")
        return 0
    rel = args.path
    if args.action == "remove":
        if data.pop(rel, None) is None:
            print(f"refused: {rel} is not in the backlog"); return 1
        write_backlog(path, data); print(f"removed: {rel}"); return 0
    if args.action == "add":
        body = data.setdefault(rel, [])
        if args.staged:
            body[:] = [l for l in body if not l.startswith("staged:")]
            body.insert(0, f"staged: {args.staged}")
        if args.poor_fit and not any(POOR_FIT in l for l in body):
            body.append(POOR_FIT)
        for q in args.question or []:
            if not any(l[6:] == q for l in body if l.startswith("- [")):
                body.append(f"- [ ] {q}")
        if args.hit:
            body.append(f"- {date.today().isoformat()} {args.hit}")
        write_backlog(path, data); print(f"added: {rel}"); return 0
    if args.action == "answer":
        body = data.get(rel)
        if body is None:
            print(f"refused: {rel} is not in the backlog"); return 1
        qs = [i for i, l in enumerate(body) if re.match(r'^- \[[ x]\]', l)]
        if not 1 <= args.n <= len(qs):
            print(f"refused: {rel} has {len(qs)} questions"); return 1
        i = qs[args.n - 1]
        body[i] = "- [x]" + body[i][5:]
        j = i + 1
        while j < len(body) and body[j].startswith("  - answer:"):
            body.pop(j)
        body.insert(i + 1, f"  - answer: {args.answer}")
        write_backlog(path, data); print(f"answered: {rel} q{args.n}"); return 0
    return 1

# ── main ─────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--root", default=str(pf.ROOT))
    ap.add_argument("--vault")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scope"); s.add_argument("scope", nargs="?", default="all")
    sub.add_parser("stage")
    s = sub.add_parser("triage"); s.add_argument("staging")
    s = sub.add_parser("apply"); s.add_argument("staging"); s.add_argument("paths", nargs="+")
    s = sub.add_parser("backlog"); bs = s.add_subparsers(dest="action", required=True)
    bs.add_parser("list")
    b = bs.add_parser("add"); b.add_argument("path"); b.add_argument("--question", action="append")
    b.add_argument("--hit"); b.add_argument("--staged"); b.add_argument("--poor-fit", action="store_true")
    b = bs.add_parser("answer"); b.add_argument("path"); b.add_argument("n", type=int); b.add_argument("answer")
    b = bs.add_parser("remove"); b.add_argument("path")
    args = ap.parse_args(argv)
    return {"scope": cmd_scope, "stage": cmd_stage, "triage": cmd_triage,
            "apply": cmd_apply, "backlog": cmd_backlog}[args.cmd](args)

if __name__ == "__main__":
    sys.exit(main())
