#!/usr/bin/env python3
"""
preflight.py — Deterministic checks for hardened workflows, ticket plans and step evidence. Stdlib only, read-only.

  preflight.py workflow <file>                    lint a workflow against templates/workflow-script.md
  preflight.py plan <ticket note> [--catalog <f>] check a ticket's ## plan before approval
  preflight.py evidence <step-N.evidence.json>    evaluate each step's `expect` against the raw responses

Prints a first line `preflight: pass` or `preflight: fail — <reasons>` (`evidence: …` for evidence), then details.
Exit code: 0 pass, 1 fail, 2 usage or unreadable input. --root <dir> points at another work folder.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path.home() / "Documents/code"
WRITE_VERBS = ("PUT", "POST", "PATCH", "DELETE")
KINDS = ("run", "ask", "think")
REQUIRED = {"run": ("do", "expect", "on_fail"), "ask": ("ask", "save"), "think": ("do", "expect")}

# ── shared parsing ───────────────────────────────────────────────────────────

def frontmatter(text):
    """Top-level `key: value` pairs of a leading --- block."""
    fm = {}
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        for line in text[4:end if end > 0 else 0].splitlines():
            m = re.match(r'^([A-Za-z_]+):\s*(.*?)\s*(#.*)?$', line)
            if m:
                fm[m.group(1)] = m.group(2).strip().strip('"\'')
    return fm

def section(text, name):
    m = re.search(rf'^## {re.escape(name)}\s*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    return m.group(1) if m else None

def strip_fences(text):
    """Drop fenced code blocks so example steps inside them are not parsed as steps."""
    return re.sub(r'^```.*?^```[^\n]*$', '', text, flags=re.S | re.M)

def steps_of(sec):
    """[(heading, {field: value})] for each `### ` step in a section."""
    out = []
    for m in re.finditer(r'^### (.+)\n((?:(?!^### ).*\n?)*)', strip_fences(sec), re.M):
        fields = {}
        for f in re.finditer(r'^- ([a-z_]+):\s*(.*)$', m.group(2), re.M):
            fields.setdefault(f.group(1), f.group(2).strip())
        out.append((m.group(1).strip(), fields))
    return out

def step_number(heading):
    m = re.match(r'([\d.]+)', heading)
    return m.group(1).rstrip(".") if m else heading

def is_write(do):
    return bool(re.match(rf'`?({"|".join(WRITE_VERBS)})\b', do or ""))

def is_read(do):
    return bool(re.match(r'`?GET\b', do or ""))

def expand(path, root):
    p = path.strip().strip("`").strip()
    p = p.replace("<root>", str(root))
    if p.startswith("~"):
        p = str(Path(p).expanduser())
    return Path(p)

def rel(path, root):
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return str(path)

def report(ok, reasons, details, label="preflight"):
    print(f"{label}: pass" if ok else f"{label}: fail — " + "; ".join(reasons))
    for d in details:
        print(f"- {d}")
    return 0 if ok else 1

# ── workflow lint ────────────────────────────────────────────────────────────

def lint_workflow(path):
    """(problems, details, stats) for one workflow file; stats = dict(run, total, hardened)."""
    text = Path(path).read_text(errors="replace")
    fm = frontmatter(text)
    problems, details = [], []
    steps = []
    for name in ("session start", "steps"):
        sec = section(text, name)
        if sec:
            steps += [(name, h, f) for h, f in steps_of(sec)]
    if not steps:
        return ["no `### ` steps under ## session start or ## steps"], details, {"run": 0, "total": 0, "hardened": bool(fm.get("hardened"))}

    saved = {}   # step number -> set of saved names
    for i, (sec_name, head, f) in enumerate(steps):
        where = f"{sec_name} › {head}"
        kind = f.get("kind", "")
        if kind not in KINDS:
            problems.append(f"{where}: kind must be one of {'/'.join(KINDS)} (got {kind or 'none'})")
            continue
        for req in REQUIRED[kind]:
            if not f.get(req):
                problems.append(f"{where}: {kind} step needs `{req}:`")
        if f.get("save"):
            names = {re.split(r'\s*=\s*', s.strip())[0] for s in f["save"].split(",") if s.strip()}
            saved[step_number(head)] = names
        for need in re.findall(r'([\w-]+)\s*\(step\s*([\d.]+)\)', f.get("needs", "")):
            name, n = need
            if n not in saved:
                problems.append(f"{where}: needs {name} from step {n}, which is not an earlier step")
            elif name not in saved[n]:
                problems.append(f"{where}: needs {name} from step {n}, but step {n} does not save it")
        if kind == "run" and is_write(f.get("do")):
            if not f.get("approval", "").lower().startswith("yes"):
                problems.append(f"{where}: a write needs `approval: yes — …`")
            verified = False
            for _, _, g in steps[i + 1:]:
                if g.get("kind") == "run" and is_write(g.get("do")):
                    break
                if g.get("kind") == "run" and is_read(g.get("do")) and g.get("expect"):
                    verified = True
                    break
            if not verified:
                problems.append(f"{where}: a write must be followed by a GET step that asserts the result")
        if re.search(r"<open question \d+>", f.get("expect", "")):
            details.append(f"{where}: open question in expect")

    total = len(steps)
    run = sum(1 for _, _, f in steps if f.get("kind") == "run")
    stats = {"run": run, "total": total, "hardened": bool(fm.get("hardened"))}
    if not fm.get("hardened"):
        problems.append("frontmatter has no `hardened: YYYY-MM-DD`")
    det = fm.get("determinism", "")
    if det and det != f"{run}/{total}":
        problems.append(f"determinism says {det}, steps count {run}/{total}")
    elif not det:
        problems.append(f"frontmatter has no `determinism: {run}/{total}`")
    if not any(f.get("kind") == "think" for _, _, f in steps) and fm.get("tier") not in ("fast", None):
        details.append(f"no think steps: tier could be fast (is {fm.get('tier')})")
    details.insert(0, f"determinism: {run}/{total}")
    return problems, details, stats

def cmd_workflow(args):
    problems, details, _ = lint_workflow(args.file)
    return report(not problems, problems, details)

# ── plan preflight ───────────────────────────────────────────────────────────

def plan_steps(text):
    sec = section(text, "plan") or ""
    out = []
    for m in re.finditer(r'^### (.+)\n((?:(?!^### ).*\n?)*)', sec, re.M):
        body = m.group(2)
        f = {k: v.strip() for k, v in re.findall(r'^- ([a-z_]+):\s*(.*)$', body, re.M)}
        aw = re.search(r'^- allowed_workflows:\s*\n((?:\s+- .*\n?)*)', body, re.M)
        f["allowed"] = re.findall(r'^\s+- (.+)$', aw.group(1), re.M) if aw else []
        out.append((m.group(1).strip(), f))
    return out

def input_files(inputs):
    """Backticked or bare names with a file extension that are not links."""
    cands = re.findall(r'`([^`]+)`', inputs) + re.findall(r'(?<![\w/.:-])([\w./-]+\.[A-Za-z0-9]{1,5})(?![\w/])', inputs)
    return sorted({c for c in cands if "://" not in c and "." in Path(c).name and not c.startswith("<")})

def check_plan(note, root, catalog_path=None):
    """Preflight for one ticket note: {"problems", "details", "steps", "hardened", "workflows"}.
    steps: [{"head", "target", "option", "tier", "domains", "paths"}] for calibration.py."""
    root, note = Path(root).expanduser(), Path(note).expanduser()
    text = note.read_text(errors="replace")
    folder = note.parent
    catalog = Path(catalog_path).expanduser().read_text(errors="replace") if catalog_path else None
    steps = plan_steps(text)
    problems, details, out_steps = [], [], []
    if not steps:
        problems.append("## plan has no `### step` headings")
    hardened = targets = 0
    for head, f in steps:
        where = head if head.lower().startswith("step") else f"step {head}"
        if not f.get("success"):
            problems.append(f"{where}: no `success:`")
        paths = ([f["target"]] if f.get("target") else []) + f["allowed"]
        if not f.get("target"):
            problems.append(f"{where}: no `target:`")
        rels = []
        for p in paths:
            path = expand(p, root)
            if not path.exists():
                problems.append(f"{where}: {p.strip('`')} does not exist")
                continue
            r = rel(path, root)
            rels.append(r)
            if catalog is not None and r not in catalog:
                problems.append(f"{where}: {r} is not in the run catalog")
        # where the steps live: the allowed workflows, else the target itself
        for p in (f["allowed"] or paths[:1]):
            path = expand(p, root)
            if not path.exists():
                continue
            targets += 1
            fm = frontmatter(path.read_text(errors="replace"))
            if fm.get("hardened"):
                hardened += 1
                wp, _, _ = lint_workflow(path)
                if any("write must be followed" in w for w in wp):
                    problems.append(f"{where}: {rel(path, root)} has a write without a verify step")
            else:
                details.append(f"{where}: {rel(path, root)} is not hardened")
        for name in input_files(f.get("inputs", "")):
            if not (folder / name).exists() and not expand(name, root).exists():
                problems.append(f"{where}: input {name} not found in the ticket folder")
        doms = sorted({m.group(2) for r in rels for m in [re.match(r'(pipelines|workflows)/([^/]+)/', r)] if m})
        tstem = Path(f.get("target", "").strip("`")).stem
        out_steps.append({"head": head, "target": tstem, "option": f.get("option", "").strip("`"),
                          "tier": f.get("tier", "").split()[0] if f.get("tier") else "",
                          "domains": doms, "paths": rels})
    details.insert(0, f"hardened: {hardened}/{targets} workflows")
    return {"problems": problems, "details": details, "steps": out_steps,
            "hardened": hardened, "workflows": targets}

def cmd_plan(args):
    try:
        r = check_plan(args.ticket, args.root, args.catalog)
    except OSError as e:
        print(f"preflight: fail — cannot read: {e}")
        return 2
    return report(not r["problems"], r["problems"], r["details"])

# ── evidence ─────────────────────────────────────────────────────────────────

def get_path(data, dotted):
    cur = data
    for part in [p for p in dotted.split(".") if p]:
        if isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return KeyError
    return cur

def literal(raw, env):
    raw = raw.strip()
    m = re.fullmatch(r'\{([\w-]+)\}', raw)
    if m:
        return env.get(m.group(1), KeyError)
    try:
        return json.loads(raw)
    except ValueError:
        return raw.strip('"\'')

def same(a, b):
    if a is KeyError or b is KeyError:
        return False
    return a == b or str(a) == str(b)

def check_one(cond, entry, body, env, folder):
    """'pass', 'fail: …' or 'manual' for one condition."""
    cond = cond.strip()
    status = entry.get("status")
    m = re.fullmatch(r'(?:status|exit)\s+(\d)(\d|x)(\d|x)|exit\s+(\d+)', cond, re.I)
    if m:
        if status is None:
            return "fail: no status recorded"
        want = m.group(4) or "".join(g for g in m.groups()[:3])
        ok = re.fullmatch(want.replace("x", r"\d"), str(status)) is not None
        return "pass" if ok else f"fail: status {status}, want {want}"
    m = re.fullmatch(r'file\s+(\S+)', cond)
    if m:
        p = folder / m.group(1)
        return "pass" if p.exists() and p.stat().st_size > 0 else f"fail: {m.group(1)} missing or empty"
    needs_body = re.search(r'\bresponse\b', cond)
    if needs_body and body is KeyError:
        return "fail: no readable response_file"
    m = re.fullmatch(r'exists\s+response((?:\.[\w-]+)*)', cond)
    if m:
        v = get_path(body, m.group(1))
        return "pass" if v is not KeyError and v is not None else f"fail: response{m.group(1)} missing"
    m = re.fullmatch(r'count\s+response((?:\.[\w-]+)*)\s*(==|>=|<=|>|<)\s*(\d+)', cond)
    if m:
        v = get_path(body, m.group(1))
        if not isinstance(v, list):
            return f"fail: response{m.group(1)} is not a list"
        n, want = len(v), int(m.group(3))
        ok = {"==": n == want, ">=": n >= want, "<=": n <= want, ">": n > want, "<": n < want}[m.group(2)]
        return "pass" if ok else f"fail: count {n}, want {m.group(2)} {want}"
    m = re.fullmatch(r'response((?:\.[\w-]+)*)\s*(==|!=)\s*(.+)', cond)
    if m:
        v, want = get_path(body, m.group(1)), literal(m.group(3), env)
        if want is KeyError:
            return f"fail: {m.group(3).strip()} was never saved"
        eq = same(v, want)
        ok = eq if m.group(2) == "==" else (v is not KeyError and not eq)
        return "pass" if ok else f"fail: response{m.group(1)} is {json.dumps(None if v is KeyError else v)}, want {m.group(2)} {json.dumps(want)}"
    return "manual"

def cmd_evidence(args):
    path = Path(args.file).expanduser()
    try:
        ev = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        print(f"evidence: fail — cannot read {path}: {e}")
        return 2
    folder = path.parent
    env = dict(ev.get("inputs") or {})
    problems, details = [], []
    for entry in ev.get("steps", []):
        env.update(entry.get("saved") or {})
    for entry in ev.get("steps", []):
        step, expect = entry.get("step", "?"), (entry.get("expect") or "").strip()
        if not expect:
            if entry.get("kind") == "run":
                problems.append(f"step {step}: no expect recorded")
            continue
        body = KeyError
        rf = entry.get("response_file")
        if rf:
            try:
                raw = (folder / rf).read_text()
                try:
                    body = json.loads(raw)
                except ValueError:
                    body = raw
            except OSError:
                pass
        for cond in re.split(r'\s+and\s+', expect):
            res = check_one(cond, entry, body, env, folder)
            details.append(f"step {step}: {cond} → {res}")
            if res.startswith("fail"):
                problems.append(f"step {step}: {res[6:]}")
    return report(not problems, problems, details, label="evidence")

# ── main ─────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--root", default=str(ROOT))
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("workflow"); w.add_argument("file")
    p = sub.add_parser("plan"); p.add_argument("ticket"); p.add_argument("--catalog")
    e = sub.add_parser("evidence"); e.add_argument("file")
    args = ap.parse_args(argv)
    try:
        return {"workflow": cmd_workflow, "plan": cmd_plan, "evidence": cmd_evidence}[args.cmd](args)
    except OSError as e:
        print(f"preflight: fail — {e}")
        return 2

if __name__ == "__main__":
    sys.exit(main())
