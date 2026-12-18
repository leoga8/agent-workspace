#!/usr/bin/env python3
"""
calibration.py — Deterministic plan scoring, would-auto-approve and the calibration log (automation/confidence.md). Stdlib only.

  calibration.py score <ticket note> [--catalog <f>] [--judge <key>:"<why>"]... [--dry-run]
      runs the plan preflight, applies every mechanical deduction plus the judgment keys the planner passes,
      writes `confidence:` (the band) and `confidence_score:` under ## plan, and prints the plan.result lines
  calibration.py shadow <ticket note>                    yes | no — <first failing condition>
  calibration.py log <ticket note> --decision approved|re-planned|rejected [--reason <word>]
  calibration.py close <ticket-id> (--final done|blocked|failed|cancelled | --drafts-edited y|n)

Judgment keys (the only deductions the model decides): target-mismatch, ambiguous, missing-input.
--root <dir> points at another work folder; --vault <dir> overrides the planner config's vault_path.
Exit code: 0 ok, 1 refused (bad input), 2 unreadable.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight as pf     # noqa: E402
import vault_notes as vn   # noqa: E402

JUDGE = {"target-mismatch": (15, "target is not one exact pipeline option"),
         "ambiguous": (15, "ticket is ambiguous or has no acceptance criteria"),
         "missing-input": (10, "an input is missing or must be fetched by hand")}
HEADER = ("| date | ticket | target | score | level | preflight | hardened | shadow | decision | reason | final | drafts_edited |\n"
          "|------|--------|--------|-------|-------|-----------|----------|--------|----------|--------|-------|---------------|")
COLS = ["date", "ticket", "target", "score", "level", "preflight", "hardened", "shadow",
        "decision", "reason", "final", "drafts_edited"]
DECISIONS = ("approved", "re-planned", "rejected")
FINALS = ("done", "blocked", "failed", "cancelled")
SCORE_RE = re.compile(r'^- confidence_score:\s*(\d+)\s*(?:#\s*(.*))?$', re.M)

def band(score):
    return "low" if score < 50 else "med" if score < 80 else "high"

def settings(root):
    s = vn.read_settings(root)
    return {"mode": s.get("AUTO_APPROVE_MODE", "shadow") or "shadow",
            "threshold": int(s.get("AUTO_APPROVE_THRESHOLD", "90") or 90),
            "targets": (s.get("AUTO_APPROVE_TARGETS") or "").split()}

def vault_dir(args):
    if args.vault:
        return Path(args.vault).expanduser()
    vn.configure(args.root)
    v = vn.read_vault_path()
    if not v:
        sys.exit(print("refused: no vault_path in the planner config (pass --vault)") or 1)
    return v

def target_name(steps):
    names = [f"{s['target']}/{s['option']}" if s["option"] else s["target"] for s in steps]
    return "+".join(dict.fromkeys(n for n in names if n)) or "—"

def plan_section(text):
    m = re.search(r'^## plan\s*\n(.*?)(?=^## |\Z)', text, re.S | re.M)
    return m

def read_score(text):
    """(score, comment) from the note's confidence_score line, or (None, "")."""
    m = plan_section(text)
    s = SCORE_RE.search(m.group(1)) if m else None
    return (int(s.group(1)), s.group(2) or "") if s else (None, "")

def comment_field(comment, key):
    m = re.search(rf'{key}:\s*([^·]+)', comment)
    return m.group(1).strip() if m else ""

def would_auto_approve(score, preflight_ok, hardened_all, needs_human, target, cfg):
    if cfg["mode"] == "off":
        return "no — AUTO_APPROVE_MODE=off"
    if score < cfg["threshold"]:
        return f"no — score {score} < {cfg['threshold']}"
    if not preflight_ok:
        return "no — preflight failed"
    if needs_human:
        return "no — needs_human"
    if not hardened_all:
        return "no — not every workflow is hardened"
    if cfg["targets"] and not any(t in target.split("+") or t in target for t in cfg["targets"]):
        return f"no — {target} not in AUTO_APPROVE_TARGETS"
    if not cfg["targets"] and cfg["mode"] != "shadow":
        return "no — AUTO_APPROVE_TARGETS is empty"
    return "yes"

def needs_human(text):
    m = plan_section(text)
    n = re.search(r'^- needs_human:\s*(\S+)', m.group(1), re.M) if m else None
    return bool(n and n.group(1).lower().startswith("true"))

def calib_rows(vault):
    return vn.read_calibration(vault)

# ── score ────────────────────────────────────────────────────────────────────

def cmd_score(args):
    note = Path(args.ticket).expanduser()
    try:
        text = note.read_text(errors="replace")
        r = pf.check_plan(note, args.root, args.catalog)
    except OSError as e:
        print(f"refused: cannot read {note}: {e}")
        return 2
    if not plan_section(text):
        print("refused: the note has no ## plan")
        return 1
    ded = []
    for p in r["problems"]:
        ded.append((20, f"preflight: {p}"))
    steps = r["steps"]
    if any(s["tier"] == "deep" for s in steps):
        ded.append((10, "a deep step"))
    doms = {d for s in steps for d in s["domains"]}
    if len(steps) > 2 or len(doms) > 1:
        ded.append((10, f"{len(steps)} steps, {len(doms)} domains"))
    hardened_all = r["workflows"] > 0 and r["hardened"] == r["workflows"]
    if not hardened_all:
        ded.append((10, f"not hardened ({r['hardened']}/{r['workflows']})"))
    target = target_name(steps)
    try:
        seen = {row.get("target") for row in calib_rows(vault_dir(args))}
    except SystemExit:
        seen = set()
    if target not in seen:
        ded.append((10, "first time for this target"))
    for j in args.judge or []:
        key, _, why = j.partition(":")
        if key not in JUDGE:
            print(f"refused: unknown judgment key {key!r} (use {', '.join(JUDGE)})")
            return 1
        pts, label = JUDGE[key]
        ded.append((pts, f"{label}{' — ' + why.strip() if why.strip() else ''}"))
    score = max(0, 100 - sum(p for p, _ in ded))
    level = band(score)
    pre = "pass" if not r["problems"] else "fail"
    hard = "y" if hardened_all else "n"
    reasons = ", ".join(f"{label} −{p}" for p, label in ded) or "none"
    line = f"- confidence_score: {score}   # preflight: {pre} · hardened: {hard} · target: {target} · {reasons}"
    if not args.dry_run:
        m = plan_section(text)
        sec = m.group(1)
        sec = re.sub(r'^- confidence:.*$', f"- confidence: {level}", sec, count=1, flags=re.M) \
            if re.search(r'^- confidence:', sec, re.M) else f"- confidence: {level}\n" + sec
        sec = re.sub(r'^- confidence_score:.*\n?', "", sec, flags=re.M)
        sec = re.sub(r'^(- confidence: .*)$', lambda mm: mm.group(1) + "\n" + line, sec, count=1, flags=re.M)
        note.write_text(text[:m.start(1)] + sec + text[m.end(1):])
    cfg = settings(args.root)
    print(f"confidence: {level} ({score}) — {reasons}")
    print(f"preflight: {pre}" + ("" if pre == "pass" else " — " + "; ".join(r["problems"])))
    print(f"hardened: {hard}")
    print(f"would auto-approve: {would_auto_approve(score, pre == 'pass', hardened_all, needs_human(text), target, cfg)}")
    return 0

# ── shadow ───────────────────────────────────────────────────────────────────

def note_facts(note):
    text = Path(note).expanduser().read_text(errors="replace")
    score, comment = read_score(text)
    if score is None:
        return None
    return {"score": score, "comment": comment, "pre": comment_field(comment, "preflight") or "fail",
            "hard": comment_field(comment, "hardened") or "n", "target": comment_field(comment, "target") or "—",
            "needs_human": needs_human(text)}

def shadow_of(f, root):
    return would_auto_approve(f["score"], f["pre"] == "pass", f["hard"] == "y", f["needs_human"], f["target"], settings(root))

def cmd_shadow(args):
    try:
        f = note_facts(args.ticket)
    except OSError as e:
        print(f"refused: {e}"); return 2
    if not f:
        print("refused: no confidence_score under ## plan (run `calibration.py score` first)"); return 1
    print(shadow_of(f, args.root))
    return 0

# ── log / close ──────────────────────────────────────────────────────────────

def ensure_log(vault):
    path = vault / vn.CALIB_FILE
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("---\ntags:\n  - calibration\n---\n\n# calibration\n\n" + HEADER + "\n")
    return path

def cmd_log(args):
    if args.decision not in DECISIONS:
        print(f"refused: decision must be one of {', '.join(DECISIONS)}"); return 1
    if args.decision != "approved" and not args.reason:
        print("refused: re-planned and rejected need --reason <word>"); return 1
    try:
        f = note_facts(args.ticket)
    except OSError as e:
        print(f"refused: {e}"); return 2
    if not f:
        print("refused: no confidence_score under ## plan"); return 1
    if settings(args.root)["mode"] == "off":
        print("skipped: AUTO_APPROVE_MODE=off"); return 0
    shadow = "y" if shadow_of(f, args.root) == "yes" else "n"
    row = [date.today().isoformat(), Path(args.ticket).stem, f["target"], str(f["score"]), band(f["score"]),
           f["pre"], f["hard"], shadow, args.decision, (args.reason or "—").split()[0], "—", "—"]
    path = ensure_log(vault_dir(args))
    text = path.read_text()
    path.write_text(text.rstrip("\n") + "\n| " + " | ".join(row) + " |\n")
    print("logged: " + " | ".join(row))
    return 0

def cmd_close(args):
    if bool(args.final) == bool(args.drafts_edited):
        print("refused: give exactly one of --final or --drafts-edited"); return 1
    if args.final and args.final not in FINALS:
        print(f"refused: final must be one of {', '.join(FINALS)}"); return 1
    if args.drafts_edited and args.drafts_edited not in ("y", "n"):
        print("refused: --drafts-edited takes y or n"); return 1
    path = vault_dir(args) / vn.CALIB_FILE
    try:
        lines = path.read_text().splitlines()
    except OSError:
        print(f"refused: no {vn.CALIB_FILE}"); return 1
    col, val = ("final", args.final) if args.final else ("drafts_edited", args.drafts_edited)
    for i in range(len(lines) - 1, -1, -1):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        if lines[i].lstrip().startswith("|") and len(cells) == len(COLS) and cells[1] == args.ticket_id:
            cells[COLS.index(col)] = val
            lines[i] = "| " + " | ".join(cells) + " |"
            path.write_text("\n".join(lines) + "\n")
            print(f"updated: {args.ticket_id} {col} = {val}")
            return 0
    print(f"refused: no row for {args.ticket_id}"); return 1

# ── main ─────────────────────────────────────────────────────────────────────

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--root", default=str(pf.ROOT))
    ap.add_argument("--vault")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score"); s.add_argument("ticket"); s.add_argument("--catalog")
    s.add_argument("--judge", action="append"); s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("shadow"); s.add_argument("ticket")
    s = sub.add_parser("log"); s.add_argument("ticket"); s.add_argument("--decision", required=True); s.add_argument("--reason")
    s = sub.add_parser("close"); s.add_argument("ticket_id"); s.add_argument("--final"); s.add_argument("--drafts-edited")
    args = ap.parse_args(argv)
    return {"score": cmd_score, "shadow": cmd_shadow, "log": cmd_log, "close": cmd_close}[args.cmd](args)

if __name__ == "__main__":
    sys.exit(main())
