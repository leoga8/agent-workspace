#!/usr/bin/env python3
"""Tests for vault_notes.pending_on_you / pending_lines. Run: python3 automation/test_pending.py"""
import tempfile
import unittest
from pathlib import Path

import vault_notes as vn

def note(vault, tid, status, extra_fm="", drafts="", log="", plan=""):
    d = Path(vault) / "raw/tickets" / tid
    d.mkdir(parents=True)
    (d / f"{tid}.md").write_text(
        f"---\nstatus: {status}\n{extra_fm}---\n## ticket\n- **Title:** t {tid}\n## plan\n{plan}\n"
        f"## drafts\n{drafts}\n## outputs\n## log\n{log}\n")

class Pending(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.v = Path(self.tmp.name) / "vault"
        self.root = Path(self.tmp.name) / "root"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def lines(self):
        return vn.pending_lines(self.v, self.root)

    def test_only_user_pending_by_natural_id(self):
        note(self.v, "inc-10", "blocked", extra_fm="due: 2020-01-01\n",
             log="- 2026-01-01 10:00 | running → blocked | orchestration | need the export")
        note(self.v, "inc-2", "failed")
        note(self.v, "linear-ABC-5", "running", extra_fm="due: 2020-01-01\n")   # overdue but the agent's: not listed
        note(self.v, "linear-ABC-6", "reported", drafts="- [ ] x — y")          # drafts closed
        out = self.lines()
        self.assertEqual(out[0], "2 pending on you")
        self.assertTrue(out[1].startswith("[inc-2] ✕ failed"))
        self.assertEqual(out[2], "[inc-10] blocked: need the export")

    def test_drafts_and_approval(self):
        note(self.v, "linear-ABC-7", "done", drafts="- [ ] reply — hello there")
        note(self.v, "linear-ABC-8", "awaiting_approval")
        out = self.lines()
        self.assertIn("[linear-ABC-7] draft · reply: reply — hello there", out)
        self.assertIn("[linear-ABC-8] approval: approve the plan", out)

    def test_blocked_is_someone_elses_until_due_draft_or_flag(self):
        from datetime import date
        today = date.today().isoformat()
        note(self.v, "b-overdue", "blocked", extra_fm="due: 2020-01-01\n")
        note(self.v, "b-today", "blocked", extra_fm=f"due: {today}\n")
        note(self.v, "b-flag", "blocked", extra_fm="due: 2999-01-01\nneeds_human: true\n")
        note(self.v, "b-draft", "blocked", extra_fm="due: 2999-01-01\n", drafts="- [ ] nudge — still waiting")
        note(self.v, "b-future", "blocked", extra_fm="due: 2999-01-01\n")
        note(self.v, "b-nodue", "blocked")
        note(self.v, "c-approval-future", "awaiting_approval", extra_fm="due: 2999-01-01\n")
        out = self.lines()
        self.assertEqual(out[0], "5 pending on you")
        shown = [l.split("]")[0] for l in out[1:]]
        self.assertEqual(shown, ["[b-draft", "[b-flag", "[b-overdue", "[b-today", "[c-approval-future"])
        self.assertIn("[c-approval-future] approval: approve the plan", out)

    def test_done_flagged_by_reconcile(self):
        note(self.v, "linear-ABC-9", "done", extra_fm="needs_human: true\n",
             log="- 2026-01-02 09:00 | done → done | reconcile | ready to mark reported")
        note(self.v, "linear-ABC-10", "done")
        out = self.lines()
        self.assertEqual(out[0], "1 pending on you")
        self.assertEqual(out[1], "[linear-ABC-9] mark reported: ready to mark reported")

    def test_plan_needs_human_and_self_improvement_last(self):
        note(self.v, "20260101-a", "planned", plan="- needs_human: true — no workflow fits")
        si = self.root / "self-improvement"
        si.mkdir()
        (si / "20260101-000000-x.md").write_text("---\ntarget: a\nstatus: new\n---\nx\n")
        (si / "20260101-000001-y.md").write_text("---\ntarget: a\nstatus: done\n---\ny\n")
        out = self.lines()
        self.assertEqual(out[0], "2 pending on you")
        self.assertTrue(out[1].startswith("[20260101-a] needs you"))
        self.assertEqual(out[-1], "[self-improvement] 1 waiting: run a retro")

    def test_handed_off_is_not_pending_and_has_closed_drafts(self):
        note(self.v, "linear-ABC-11", "handed_off", extra_fm="needs_human: true\n", drafts="- [ ] nudge — hello")
        self.assertEqual(self.lines(), ["0 pending on you"])
        t = vn.read_ticket(self.v, "linear-ABC-11")
        self.assertIn(t["status"], vn.CLOSED_LOCAL)
        self.assertIn(t["status"], vn.DRAFTS_CLOSED)

    def test_handed_off_open_in_source_is_not_a_mismatch(self):
        self.assertFalse(vn.external_mismatch({"status": "handed_off", "external": "In Progress"}))
        self.assertTrue(vn.external_mismatch({"status": "running", "external": "Done"}))

    def test_empty(self):
        self.assertEqual(self.lines(), ["0 pending on you"])

class Sorting(unittest.TestCase):
    def test_today_order(self):
        from datetime import date, timedelta
        t0 = date.today()
        def mk(tid, status, due=None):
            return {"id": tid, "status": status, "due": due}
        tickets = [mk("rep", "reported"), mk("done", "done"), mk("canc", "cancelled"), mk("zoff", "handed_off"),
                   mk("fut", "running", t0 + timedelta(days=3)),
                   mk("blk", "blocked", t0 - timedelta(days=1)),
                   mk("new-nodue", "new"), mk("run-today", "running", t0),
                   mk("run-late", "running", t0 - timedelta(days=2)), mk("fail", "failed")]
        got = [t["id"] for t in vn.sort_tickets(tickets)]
        self.assertEqual(got, ["run-late", "run-today", "new-nodue", "blk", "fail", "fut", "done", "rep", "canc", "zoff"])

if __name__ == "__main__":
    unittest.main()
