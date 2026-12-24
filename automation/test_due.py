#!/usr/bin/env python3
"""Tests for due.py. Run: python3 automation/test_due.py"""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import due

NOW = datetime(2026, 12, 24, 9, 0)

def note(vault, tid, status, fm=""):
    d = Path(vault) / "raw/tickets" / tid
    d.mkdir(parents=True)
    (d / f"{tid}.md").write_text(f"---\nstatus: {status}\n{fm}---\n## ticket\n- **Title:** t\n## log\n")
    return d / f"{tid}.md"

class Due(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.v = Path(self.tmp.name) / "vault"

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_lists_only_open_tickets_without_due(self):
        note(self.v, "a-open-nodue", "running")
        note(self.v, "b-empty-due", "new", "due:\n")
        note(self.v, "c-has-due", "blocked", "due: 2026-12-30\n")
        note(self.v, "d-datetime", "planned", "due: 2026-12-30T09:00:00\n")
        note(self.v, "e-done", "done")
        note(self.v, "f-handed-off", "handed_off")
        self.assertEqual(due.missing(self.v), ["a-open-nodue", "b-empty-due"])

    def test_missing_cli_exit_codes(self):
        note(self.v, "a", "new")
        with self.assertRaises(SystemExit) as e:
            due.main(["missing", str(self.v)])
        self.assertEqual(e.exception.code, 1)
        p = self.v / "raw/tickets/a/a.md"
        due.main(["set", str(p), "2026-12-24", "--how", "default"])
        due.main(["missing", str(self.v)])   # nothing missing: returns

    def test_set_fills_empty_or_absent_due_and_logs(self):
        for fm in ("due:\n", ""):
            text = Path(note(self.v / fm.strip().replace(":", "x"), "t", "new", fm)).read_text()
            out = due.set_due(text, "2026-12-24", "user", NOW)
            self.assertIn("\ndue: 2026-12-24\n", out)
            self.assertEqual(out.count("due:"), 1)
            self.assertTrue(out.rstrip().endswith("| new → new | orchestration | due set to 2026-12-24 (user)"))

    def test_set_refuses_existing_due_bad_date_and_bad_how(self):
        text = "---\nstatus: new\ndue: 2026-12-30\n---\n## log\n"
        with self.assertRaises(ValueError): due.set_due(text, "2026-12-24", "user", NOW)
        text = "---\nstatus: new\ndue:\n---\n## log\n"
        with self.assertRaises(ValueError): due.set_due(text, "tomorrow", "user", NOW)
        with self.assertRaises(ValueError): due.set_due(text, "2026-12-24", "guess", NOW)

if __name__ == "__main__":
    unittest.main()
