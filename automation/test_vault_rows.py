#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["textual>=1.0"]
# ///
"""Every row of every tab previews a real file. Run: uv run automation/test_vault_rows.py"""
import tempfile
import unittest
from pathlib import Path

import vault
import vault_notes as vn

HEADER = ("| date | ticket | target | score | level | preflight | hardened | shadow | decision | reason | final | drafts_edited |\n"
          "|------|--------|--------|-------|-------|-----------|----------|--------|----------|--------|-------|---------------|\n")

class CalibrateRows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.v = Path(self.tmp.name)
        (self.v / "raw").mkdir()
        (self.v / vn.CALIB_FILE).write_text(
            HEADER
            + "| 2026-01-02 | a | onboard/config | 85 | high | pass | y | y | approved | — | done | n |\n"
            + "| 2026-01-02 | b | investigate | 40 | low | pass | n | n | re-planned | scope | — | — |\n")
        (self.v / vn.BACKLOG_FILE).write_text(
            "# harden backlog\n\n## workflows/x/prompts/x.md\n- [ ] open question\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_row_previews_an_existing_file(self):
        rows = vault.calibrate_rows(self.v)
        self.assertGreater(len(rows), 4)
        for row in rows:
            f = Path(vault.file_of(row))
            self.assertTrue(f.is_file(), f"{row[0]} -> {f}")

    def test_stat_rows_show_the_log_and_backlog_rows_the_backlog(self):
        rows = {r[0]: r for r in vault.calibrate_rows(self.v)}
        self.assertEqual(Path(vault.file_of(rows["~all"])), self.v / vn.CALIB_FILE)
        backlog = [r for k, r in rows.items() if k.startswith("~b:")]
        self.assertTrue(backlog)
        self.assertEqual(Path(vault.file_of(backlog[0])), self.v / vn.BACKLOG_FILE)

    def test_file_wins_over_path_and_key(self):
        self.assertEqual(vault.file_of(("k", [], "", {"file": "/a", "path": "/b"}, "")), "/a")
        self.assertEqual(vault.file_of(("/k.md", [], "", {"kind": "ticket"}, "")), "/k.md")

if __name__ == "__main__":
    unittest.main()
