#!/usr/bin/env python3
"""
vault_notes.py — Shared, read-only parsers for the work vault (runs, tickets, notes).
Stdlib only. Used by vault.py.
Call configure(root) first when the work folder isn't ~/code.
"""
import glob
import json
import os
import re
import subprocess
import time
from datetime import date, datetime
from pathlib import Path

def read_settings(work_dir=Path.home() / "code"):
    """automation/settings.env over settings.example.env (KEY=value lines, as lib.zsh reads them)."""
    out = {"PLANNER": "work", "MORNING_SOURCES": "linear helpscout slack"}
    for name in ("settings.example.env", "settings.env"):
        try:
            lines = (Path(work_dir) / "automation" / name).read_text().splitlines()
        except OSError:
            continue
        for line in lines:
            m = re.match(r'\s*([A-Z_]+)=(.*)', line)
            if m:
                out[m.group(1)] = m.group(2).strip().strip('"\'')
    return out

WORK_DIR   = Path.home() / "code"
ORIG_DIR   = Path.home() / "code"   # root the copied config.md points at
PLANNER    = read_settings(WORK_DIR)["PLANNER"]
CONFIG     = WORK_DIR / f"planner/{PLANNER}/config.md"
AGENT_NAME = "work-morning"                    # Rex session label, as in lib.zsh
ORCH_LABEL = "orchestrator"                    # the orchestrator's tab
CHECK_TAB  = "ticket-checks"                   # not a worker
REX        = Path.home() / "Library/Application Support/com.superlogical.rex/RexServer/Versions/Current/Rex Server.app/Contents/MacOS/rex"
TOOL_FILE  = Path.home() / ".local/share/automation/session-tool.txt"
# Files beside the run notes in raw/runs that aren't runs (see check-tickets.sh).
# Workers also write step and reconcile result files there (*.result.md).
RUN_SIDE_SUFFIXES = ("-catalog.md", ".summary.md", "-reconcile.md", ".result.md")

def configure(root):
    """Point the helpers at another copy of the work folder (e.g. ~/Downloads/code)."""
    global WORK_DIR, PLANNER, CONFIG
    WORK_DIR = Path(root).expanduser()
    PLANNER  = read_settings(WORK_DIR)["PLANNER"]
    CONFIG   = WORK_DIR / f"planner/{PLANNER}/config.md"

# ── helpers ──────────────────────────────────────────────────────────────────

def read_vault_path():
    try:
        text = CONFIG.read_text()
        m = re.search(r'\*\*vault_path:\*\*\s*(.+)', text)
        if m:
            p = Path(os.path.expanduser(m.group(1).strip()))
            # config.md may come from another machine: remap ~/code → WORK_DIR
            try:
                return WORK_DIR / p.relative_to(ORIG_DIR)
            except ValueError:
                return p
    except Exception:
        pass
    return None

def is_run_side_file(path):
    """Daily-source summaries, catalogs, reconcile tables and worker result files written beside the runs."""
    return str(path).endswith(RUN_SIDE_SUFFIXES)

def is_run_note(path):
    """A run note: its frontmatter tags include `run` (as the tickets orchestration writes it)."""
    return "run" in read_frontmatter(path)["tags"]

def find_run_file(vault):
    """Today's run note, else the latest one (stale copy). Within a pattern, a note tagged
    `run` always wins; only when none is tagged does the newest non-side file count."""
    if not vault:
        return None
    def pick(pat):
        files = sorted(glob.glob(str(vault / "raw/runs" / pat)), key=os.path.getmtime, reverse=True)
        tagged = next((f for f in files if is_run_note(f)), None)
        untagged = next((f for f in files if not is_run_side_file(f)), None)
        return tagged or untagged
    today = date.today().strftime("%Y-%m-%d")
    f = pick(f"{today}-*.md") or pick("*.md")
    return Path(f) if f else None

def section(text, name):
    m = re.search(rf'^## {name}\s*\n(.*?)(?=\n## |\Z)', text, re.S | re.M)
    return m.group(1) if m else None

def parse_run_ids(run_file):
    if not run_file or not run_file.exists():
        return []
    text = run_file.read_text()
    sec  = section(text, "tickets")
    if sec is not None:
        ids = [x.split("|")[0].strip() for x in re.findall(r'\[\[([^\]]+)\]\]', sec)]
    else:
        ids = re.findall(r'\b([A-Z]+-\d+)\b', text)
    seen, out = set(), []
    for x in ids:
        if x not in seen:
            seen.add(x); out.append(x)
    return out

def read_ticket(vault, tid):
    path = vault / "raw/tickets" / tid / f"{tid}.md"
    base = {"id": tid, "status": "new", "title": "", "meta": "", "human": False,
            "external": "", "tier": "", "url": "", "due": None,
            "created": "", "ask": "", "updated": None,
            "plan": [], "drafts": [], "outputs": [], "log": [], "results": []}
    if not path.exists():
        return base
    base["results"] = read_results(path.parent)

    text = path.read_text()

    for key, field in (("status", "status"), ("external_status", "external"),
                       ("tier", "tier"), ("url", "url")):
        m = re.search(rf'^{key}:[ \t]*(.*)$', text, re.M)
        if m and m.group(1).strip(): base[field] = m.group(1).strip()

    if re.search(r'^needs_human:[ \t]*true\b', text, re.M | re.I):   # frontmatter flag (e.g. reconcile: ready to mark reported)
        base["human"] = True

    m = re.search(r'^due:\s*(\d{4}-\d{2}-\d{2})', text, re.M)
    if m: base["due"] = date.fromisoformat(m.group(1))

    # title: "- **Title:** …", else first plain line under ## ticket
    sec = section(text, "ticket") or ""
    m = re.search(r'\*\*Title:\*\*\s*(.+)', sec)
    if m:
        base["title"] = m.group(1).strip()[:60]
    else:
        for line in sec.splitlines():
            line = line.strip()
            if line and not line.startswith(">"):
                base["title"] = line[:60]; break
    m = re.search(r'\*\*Created:\*\*\s*(.+)', sec)
    if m: base["created"] = m.group(1).strip()
    m = re.search(r'\*\*Ask:\*\*\s*(.+)', sec)
    if m: base["ask"] = m.group(1).strip()

    # plan: "### step N — text ✅/⏸" headings, else a flat list
    sec = section(text, "plan")
    if sec:
        meta = re.findall(r'^- (confidence|confidence_score|needs_human):\s*(\S+)', sec, re.M)
        base["meta"] = "  ".join(f"{k}: {v}" for k, v in meta)
        if any(k == "needs_human" and v.lower().startswith("true") for k, v in meta):
            base["human"] = True
        steps = re.findall(r'^### step\s*(.+)\n((?:(?!### ).*\n?)*)', sec, re.M)
        if steps:
            for s, body in steps:
                done   = "✅" in s or "skipped" in s
                active = not done and "⏸" in s
                clean  = re.sub(r'^\d+\s*[✅⏸]?\s*[—:-]?\s*|[✅⏸]', '', s).strip()
                m = re.search(r'^\s*- success:\s*(.+)$', body, re.M)
                base["plan"].append({"text": clean or s, "done": done, "active": active,
                                     "success": m.group(1).strip() if m else ""})
        else:
            for line in sec.splitlines():
                line = line.strip()
                if not line or re.match(r'- (confidence|confidence_score|needs_human):', line): continue
                done   = bool(re.search(r'\[x\]', line, re.I))
                active = not done and '**' in line
                clean  = re.sub(r'^-\s*(\[.\]\s*)?|\*\*|^\d+\.\s*', '', line).strip()
                if clean:
                    base["plan"].append({"text": clean, "done": done, "active": active,
                                         "success": ""})
        # nothing marked active: highlight the first unfinished step while it's in flight
        if base["status"] in ("running", "blocked") and not any(p["active"] for p in base["plan"]):
            for p in base["plan"]:
                if not p["done"]:
                    p["active"] = True; break

    # drafts — unchecked "- [ ] label — body" items (+ indented continuation lines)
    sec = section(text, "drafts")
    if sec:
        for block in re.split(r'\n(?=- \[)', sec.strip()):
            m = re.match(r'- \[ \]\s*(.*)', block, re.S)
            if not m: continue
            first, _, rest = m.group(1).partition("\n")
            label, _, body = first.partition(" — ")
            body = " ".join([body] + [l.strip() for l in rest.splitlines()]).strip()
            base["drafts"].append({"label": label.strip(), "body": (body or label)[:300]})

    # outputs — last 2 top-level entries (+ their indented sub-bullets)
    sec = section(text, "outputs")
    if sec:
        entries = []
        for line in sec.splitlines():
            if line.startswith("- "):
                entries.append(line[2:].strip())
            elif line.strip() and entries:
                entries[-1] += " " + line.strip()
        base["outputs"] = [e[:300] for e in entries[-2:]]

    # log — last 6 lines; newest timestamp = last activity
    sec = section(text, "log")
    if sec:
        entries = [l.lstrip('- ').strip() for l in sec.splitlines()
                   if l.strip().startswith('-')]
        base["log"] = entries[-6:]
        stamps = re.findall(r'^- (\d{4}-\d{2}-\d{2} \d{2}:\d{2})', sec, re.M)
        if stamps:
            base["updated"] = datetime.strptime(max(stamps), "%Y-%m-%d %H:%M")
    if not base["updated"]:   # no timestamped log: when the note last changed
        base["updated"] = datetime.fromtimestamp(path.stat().st_mtime)

    return base

def result_files(folder):
    """A ticket's worker result files (plan.result.md, step-<n>.result.md), newest first."""
    return sorted(Path(folder).glob("*.result.md"), key=os.path.getmtime, reverse=True)

def read_results(folder, keep=2, lines=15):
    """The newest result files: [{"name", "text"}], each cut to `lines` lines."""
    out = []
    for f in result_files(folder)[:keep]:
        try:
            text = f.read_text(errors="replace").strip().splitlines()[:lines]
        except OSError:
            continue
        out.append({"name": f.name.removesuffix(".result.md"), "text": "\n".join(text)})
    return out

CLOSED_LOCAL    = ("done", "reported", "cancelled", "handed_off")
CLOSED_EXTERNAL = ("Done", "Canceled", "closed")
DRAFTS_CLOSED   = ("reported", "cancelled", "handed_off")   # a `done` ticket may still wait for approval of its drafts

def external_mismatch(t):
    if not t["external"] or t["status"] == "handed_off": return False   # handed off: still open in the source, not ours
    return (t["status"] in CLOSED_LOCAL) != (t["external"] in CLOSED_EXTERNAL)

def due_tag(t):
    if not t["due"]: return ""
    d = (t["due"] - date.today()).days
    return "today" if d == 0 else f"{d:+d}d"

def ago(dt):
    if not dt: return ""
    m = int((datetime.now() - dt).total_seconds() // 60)
    if m < 60:   return f"{max(m, 0)}m"
    if m < 1440: return f"{m // 60}h"
    return f"{m // 1440}d"

def rex_json(*args):
    """Runs rex and parses its JSON output (block calls print JSON without --json)."""
    flag = [] if args[0] == "block" else ["--json"]
    r = subprocess.run([str(REX), *args, *flag], capture_output=True, text=True, timeout=3)
    return json.loads(r.stdout)

def todays_tool():
    """The agent work-morning.sh started today (claudecode / opencode), or ""."""
    try:
        day, _, tool = TOOL_FILE.read_text().strip().partition(" ")
        return tool if day == date.today().isoformat() else ""
    except OSError:
        return ""

def agent_tabs():
    """[(tab, state)] for the work session's orchestrator and worker tabs, same
    lookups as lib.zsh. A tab with no agent in it is left out. Without Rex:
    [("no Rex", <today's agent or "not started">)]. Rex but no session: [] (offline)."""
    if not REX.exists():
        return [("no Rex", todays_tool() or "not started")]
    try:
        sessions = rex_json("ls")["sessions"]
        if not any(s.get("label") == AGENT_NAME for s in sessions):
            return []
        tabs = []
        for w in rex_json("window", "ls", "-s", AGENT_NAME)["windows"]:
            if w.get("label") == CHECK_TAB or not w.get("focused_block_id"):
                continue
            recs = rex_json("block", "call", "-s", AGENT_NAME, "-b", w["focused_block_id"], "program_status")["records"]
            root = next((r for r in recs if r.get("id") is None), None)
            if root and (root.get("app") or root.get("effective_app")) in ("claude-code", "opencode"):
                tabs.append((w.get("label") or "?", root.get("state") or "unknown"))
        # orchestrator first, then workers by name
        return sorted(tabs, key=lambda t: (t[0] != ORCH_LABEL, t[0]))
    except Exception:
        return []

# ── statuses ──────────────────────────────────────────────────────────────────

SYMS = {"done": "●", "reported": "✓", "running": "◉", "approved": "◎",
        "blocked": "◈", "failed": "✕", "awaiting_approval": "◇",
        "planned": "○", "new": "·", "cancelled": "–", "handed_off": "↪"}
STATUS_ORDER = ["running", "blocked", "failed", "awaiting_approval", "approved",
                "planned", "new", "done", "reported", "cancelled", "handed_off"]
DONE_STATUSES = ("done", "reported")

def sym(status): return SYMS.get(status, "·")

WORKING_ORDER = ["running", "approved", "awaiting_approval", "planned", "new"]   # being worked on, in this order
STUCK = ("blocked", "failed")   # waiting on someone; listed under the working tickets

def sort_key(t, today=None):
    """Open tickets first, due now/overdue/no due date before future-due, working before blocked/failed,
    earliest due first; then done, reported, cancelled and handed off. Ties by id."""
    today = today or date.today()
    status, due = t["status"], t["due"]
    if status in ("cancelled", "handed_off"): group = 4
    elif status == "reported": group = 3
    elif status == "done": group = 2
    elif due and due > today: group = 1
    else: group = 0
    sub = 1 if status in STUCK else 0
    work = WORKING_ORDER.index(status) if status in WORKING_ORDER else len(WORKING_ORDER)
    return (group, sub, due or date.max, work, natural_key(display_id(t["id"])))

def sort_tickets(tickets):
    return sorted(tickets, key=sort_key)

# ── what is pending on the user (one definition: the Attention tab and `pending` both use it) ──

def natural_key(s):
    """'inc-2' sorts before 'inc-10'."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', s)]

def display_id(tid):
    return tid.removeprefix("linear-")

LOG_NOTE = re.compile(r'^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}\s*[|—–-]?\s*')

def last_log_note(t):
    """The note part of the newest `## log` line (the agent's question or block reason), or ''."""
    for line in reversed(t["log"]):
        parts = [p.strip() for p in line.split("|")]
        note = parts[-1] if len(parts) >= 4 else LOG_NOTE.sub("", line).strip()
        if note:
            return note
    return ""

def pending_on_you(tickets):
    """Tickets whose next move is the user's, sorted by id: failed, blocked, needs_human, awaiting approval, drafts to approve.
    Each: {id, shown, why, style, ask, search, ticket}.
    `awaiting_approval` is always the user's move, so it is always listed. `blocked` means waiting on someone else,
    so it is listed only when due today or earlier, or it has an open draft (e.g. a nudge) or a needs_human flag;
    a blocked ticket with a future due and nothing else needs nothing from the user today."""
    out = []
    today = date.today()
    for t in tickets:
        status = t["status"]
        drafts = [] if status in DRAFTS_CLOSED else t["drafts"]
        reasons = []   # (rank, text, style)
        if status == "failed":  reasons.append((0, "✕ failed", "red"))
        if status == "blocked" and ((t["due"] is not None and t["due"] <= today) or drafts or t["human"]):
            reasons.append((1, "blocked", "yellow"))
        if drafts:
            reasons.append((2, f"draft · {drafts[0]['label']}"[:30] if len(drafts) == 1 else f"{len(drafts)} drafts", "yellow"))
        if status == "awaiting_approval" and not drafts: reasons.append((2, "approval", "yellow"))
        if t["human"] and status not in DRAFTS_CLOSED and not reasons:
            reasons.append((3, "mark reported" if status == "done" else "needs you", "yellow"))
        if not reasons:
            continue
        reasons.sort()
        ask = last_log_note(t) if status in ("failed", "blocked", "awaiting_approval") or t["human"] else ""
        if not ask and drafts:
            ask = f"{drafts[0]['label']} — {drafts[0]['body']}"
        if not ask and status == "awaiting_approval":
            ask = "approve the plan"
        out.append({"id": t["id"], "shown": display_id(t["id"]), "why": " · ".join(r[1] for r in reasons),
                    "style": reasons[0][2], "ask": ask,
                    "search": " ".join(r[1] for r in reasons) + " " + " ".join(d["label"] for d in drafts) + " " + ask,
                    "ticket": t})
    return sorted(out, key=lambda e: natural_key(e["shown"]))

def improve_waiting(root=None):
    """self-improvement entries a retro hasn't handled (status new), newest first."""
    base = Path(root or WORK_DIR) / "self-improvement"
    files = sorted(base.glob("*.md"), reverse=True) if base.is_dir() else []
    return [f for f in files if (read_frontmatter(f).get("status") or "new") == "new"]

def pending_lines(vault, root=None):
    """The lines `pending` prints: a count, then `[<ticket-id>] why: ask` per ticket by id, self-improvement last."""
    tickets = []
    base = Path(vault) / "raw/tickets"
    if base.is_dir():
        tickets = [read_ticket(Path(vault), d.name) for d in sorted(base.iterdir())
                   if (d / f"{d.name}.md").exists()]
    items, waiting = pending_on_you(tickets), improve_waiting(root)
    lines = [f"{len(items) + (1 if waiting else 0)} pending on you"]
    for e in items:
        lines.append(f"[{e['id']}] {e['why']}" + (f": {e['ask']}" if e["ask"] else ""))
    if waiting:
        lines.append(f"[self-improvement] {len(waiting)} waiting: run a retro")
    return lines

# ── generic notes ────────────────────────────────────────────────────────────

def read_frontmatter(path):
    """Top-level `key: value` pairs and the tag list from a note's frontmatter (reads only the block)."""
    fm = {"tags": []}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            if f.readline().strip() != "---":
                return fm
            key = None
            for line in f:
                if line.strip() == "---":
                    break
                m = re.match(r'^([A-Za-z_]+):\s*(.*)$', line)
                if m:
                    key, val = m.group(1), m.group(2).strip().strip('"')
                    if key != "tags" and val:
                        fm[key] = val
                elif key == "tags" and line.strip().startswith("- "):
                    tag = line.strip()[2:].strip()
                    if tag: fm["tags"].append(tag)
    except OSError:
        pass
    return fm

def note_title(path, fm=None):
    """frontmatter title, else the first `# heading` / `**Title:**` line, else the filename."""
    fm = fm if fm is not None else read_frontmatter(path)
    if fm.get("title"):
        return fm["title"]
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i > 60: break
                m = re.match(r'^#\s+(.+)', line) or re.search(r'\*\*Title:\*\*\s*(.+)', line)
                if m: return m.group(1).strip()
    except OSError:
        pass
    return Path(path).stem

def note_meta(path):
    """Title, status and due date for any note: frontmatter first, then the first Tasks-plugin line."""
    fm   = read_frontmatter(path)
    meta = {"title": note_title(path, fm), "status": fm.get("status", ""), "due": None,
            "mtime": datetime.fromtimestamp(os.path.getmtime(path)), "url": fm.get("url") or fm.get("source", "")}
    m = re.match(r'(\d{4}-\d{2}-\d{2})', fm.get("due", "") or fm.get("date", ""))
    if m and "due" in fm:
        meta["due"] = date.fromisoformat(m.group(1))
    if not meta["status"] or not meta["due"]:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f):
                    if i > 40: break
                    m = re.match(r'^\s*- \[(.)\]\s.*?(?:📅\s*(\d{4}-\d{2}-\d{2}))?', line)
                    if m:
                        if not meta["status"]:
                            meta["status"] = {"x": "done", " ": "open", "-": "cancelled"}.get(m.group(1), "")
                        d = re.search(r'📅\s*(\d{4}-\d{2}-\d{2})', line)
                        if d and not meta["due"]:
                            meta["due"] = date.fromisoformat(d.group(1))
                        break
        except OSError:
            pass
    if not meta["status"] and "done" in fm["tags"]:
        meta["status"] = "done"
    return meta

# ── calibration (automation/confidence.md) ───────────────────────────────────

CALIB_FILE   = "raw/calibration.md"
BACKLOG_FILE = "raw/harden-backlog.md"
SCORE_BANDS  = ((90, 100), (80, 89), (50, 79), (0, 49))   # finer at the top, where a threshold sits

def read_calibration(vault):
    """Rows of the calibration table as dicts (header names as keys); [] if there is no log."""
    try:
        lines = (Path(vault) / CALIB_FILE).read_text(errors="replace").splitlines()
    except (OSError, TypeError):
        return []
    rows, head = [], None
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if head is None:
            head = [c.lower() for c in cells]
        elif not all(set(c) <= set("-: ") for c in cells):
            rows.append(dict(zip(head, cells)))
    return rows

def calib_stats(rows):
    """Counts for a group of calibration rows: n, approved as planned, done of closed, shadow yes, shadow misses."""
    def score(r):
        try: return int(r.get("score", ""))
        except ValueError: return None
    approved = [r for r in rows if r.get("decision") == "approved"]
    closed   = [r for r in rows if r.get("final", "—") not in ("—", "", "-")]
    done     = [r for r in closed if r.get("final") in ("done", "reported")]
    shadow   = [r for r in rows if r.get("shadow") == "y"]
    # a shadow "yes" the user would not have wanted: changed plan, bad ending, or edited drafts
    miss = [r for r in shadow if r.get("decision") != "approved"
            or r.get("final") in ("failed", "blocked", "cancelled") or r.get("drafts_edited") == "y"]
    return {"n": len(rows), "approved": len(approved), "closed": len(closed), "done": len(done),
            "shadow": len(shadow), "miss": len(miss),
            "hardened": sum(1 for r in rows if r.get("hardened") == "y"),
            "scores": [s for s in map(score, rows) if s is not None]}

def calib_band(rows, lo, hi):
    out = []
    for r in rows:
        try:
            if lo <= int(r.get("score", "")) <= hi: out.append(r)
        except ValueError:
            pass
    return out

def read_backlog(vault):
    """[(workflow path, open items, lines added by runs)] from the harden backlog."""
    try:
        text = (Path(vault) / BACKLOG_FILE).read_text(errors="replace")
    except (OSError, TypeError):
        return []
    out = []
    for m in re.finditer(r'^## (.+)\n((?:(?!^## ).*\n?)*)', text, re.M):
        body = m.group(2)
        out.append((m.group(1).strip(), len(re.findall(r'^\s*- \[ \]', body, re.M)),
                    len(re.findall(r'^- \d{4}-\d{2}-\d{2} ', body, re.M))))
    return out

if __name__ == "__main__":
    import argparse, sys
    ap = argparse.ArgumentParser(description="What is pending on the user, from the vault (same list as the Attention tab)")
    ap.add_argument("command", choices=["pending"])
    ap.add_argument("--root", default="~/code")
    args = ap.parse_args()
    configure(args.root)
    vault = read_vault_path()
    if not vault or not vault.is_dir():
        sys.exit(f"vault not found (vault_path in {CONFIG} → {vault})")
    print("\n".join(pending_lines(vault, WORK_DIR)))
