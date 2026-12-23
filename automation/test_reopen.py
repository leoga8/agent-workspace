#!/usr/bin/env python3
"""Tests for reopen. Run: python3 automation/test_reopen.py"""
import unittest
from datetime import datetime

import reopen as ro
import vault_notes as vn

NOW = datetime(2026, 1, 5, 9, 30)

def note(status, plan="- step one ✅\n- confidence: high\n- confidence_score: 92", extra="", history=""):
    return (f"---\ntags:\n  - ticket\nstatus: {status}\n{extra}external_status: Done\n---\n\n## ticket\n- **Title:** t\n\n"
            f"## plan\n{plan}\n\n## drafts\n- [-] reply — x (cancelled 2026-01-01: not sent when reported)\n\n## outputs\nfound it\n\n"
            f"{history}## log\n- 2026-01-01 10:00 | done → reported | user | sent\n")

class Reopen(unittest.TestCase):
    def test_reported_reopens_to_planned(self):
        out, old = ro.reopen(note("reported", extra="needs_human: true\n"), "customer replied", "In Progress", NOW)
        self.assertEqual(old, "reported")
        self.assertIn("status: planned\n", out)
        self.assertNotIn("needs_human", out)
        self.assertIn("external_status: In Progress", out)
        self.assertTrue(out.rstrip().endswith("- 2026-01-05 09:30 | reported → planned | user | reopened: customer replied"))

    def test_old_plan_moves_to_history_and_score_is_not_read_again(self):
        out, _ = ro.reopen(note("cancelled"), "back on", None, NOW)
        plan = ro.get_section(out, "plan").group(1)
        self.assertEqual(plan.strip(), "")
        hist = ro.get_section(out, "history").group(1)
        self.assertIn("### plan until 2026-01-05 (reopened from cancelled)", hist)
        self.assertIn("- step one ✅", hist)
        import calibration as cal
        self.assertIsNone(cal.SCORE_RE.search(plan))
        self.assertIn("external_status: Done", out)      # untouched without --external-status

    def test_drafts_and_outputs_stay(self):
        out, _ = ro.reopen(note("done"), "again", None, NOW)
        self.assertIn("- [-] reply — x (cancelled 2026-01-01", ro.get_section(out, "drafts").group(1))
        self.assertIn("found it", ro.get_section(out, "outputs").group(1))

    def test_second_reopen_appends_to_history(self):
        once, _ = ro.reopen(note("reported"), "one", None, NOW)
        twice_src = once.replace("## plan\n\n", "## plan\n- new step\n\n", 1).replace("status: planned", "status: reported", 1)
        twice, _ = ro.reopen(twice_src, "two", None, datetime(2026, 1, 9, 8, 0))
        hist = ro.get_section(twice, "history").group(1)
        self.assertEqual(hist.count("### plan until"), 2)
        self.assertIn("### plan until 2026-01-09", hist)

    def test_refuses_open_statuses_and_empty_reason(self):
        for s in ("running", "blocked", "planned", "new"):
            with self.assertRaises(ValueError):
                ro.reopen(note(s), "x", None, NOW)
        with self.assertRaises(ValueError):
            ro.reopen(note("done"), "  ", None, NOW)

    def test_reopened_note_is_a_working_ticket(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "raw/tickets/linear-ABC-1"
            folder.mkdir(parents=True)
            out, _ = ro.reopen(note("reported"), "again", None, NOW)
            (folder / "linear-ABC-1.md").write_text(out)
            t = vn.read_ticket(Path(d), "linear-ABC-1")
            self.assertEqual(t["status"], "planned")
            self.assertNotIn(t["status"], vn.CLOSED_LOCAL)

if __name__ == "__main__":
    unittest.main()
