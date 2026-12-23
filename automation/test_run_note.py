#!/usr/bin/env python3
"""Tests for run_note. Run: python3 automation/test_run_note.py"""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import run_note as rn
import vault_notes as vn

class RunNote(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "raw/runs/2026-01-02-run.md"

    def tearDown(self):
        self.tmp.cleanup()

    def test_creates_note_tagged_and_unreconciled(self):
        self.assertTrue(rn.ensure(self.path, []))
        self.assertTrue(vn.is_run_note(self.path))
        self.assertFalse(rn.is_reconciled(self.path))
        self.assertIn("| run started |", self.path.read_text())

    def test_second_ensure_adds_ids_once(self):
        rn.ensure(self.path, [("linear-ABC-1", "one")])
        self.assertFalse(rn.ensure(self.path, [("linear-ABC-1", "one"), ("linear-ABC-2", "")]))
        self.assertEqual(vn.parse_run_ids(self.path), ["linear-ABC-1", "linear-ABC-2"])
        self.assertEqual(self.path.read_text().count("| run started |"), 2)

    def test_mark_reconciled(self):
        rn.ensure(self.path, [])
        rn.mark_reconciled(self.path, "3 open tickets: 1 nudge")
        self.assertTrue(rn.is_reconciled(self.path))
        self.assertIn("| reconciled | 3 open tickets: 1 nudge", self.path.read_text())
        self.assertEqual(vn.read_frontmatter(self.path)["tags"], ["run"])

    def test_mark_reconciled_on_old_note_without_key(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("---\ntags:\n  - run\ndate: 2026-01-02\n---\n\n## tickets\n\n## log\n")
        rn.mark_reconciled(self.path, "0 open tickets")
        self.assertTrue(rn.is_reconciled(self.path))

    def test_ids_listed_by_ensure_are_found(self):
        rn.ensure(self.path, [("20261224-slug", "x")])
        self.assertIn("20261224-slug", vn.parse_run_ids(self.path))
        self.assertNotIn("linear-ABC-9", vn.parse_run_ids(self.path))

    def test_bad_ticket_id_refused(self):
        with self.assertRaises(SystemExit):
            rn.parse_ticket("../x")

if __name__ == "__main__":
    unittest.main()
