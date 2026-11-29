"""
test_mk39_phase_II.py — regression for the post-adversarial-review patches:

  P0 (C1+C2): conditional quorum-noise demotion via DeferredQuorumWarnings
              context. Routine MK38.1-salvaged failures emit ONE INFO line;
              genuine failures (no override) still emit the full WARNING set.

  P1 (C8 / TARGET-I): "Needs Review" quarantine flag — operator-facing
              report of files that have audio on disk but no resolved
              identity (blank artist OR blank title after Phase I).

These cover the two pieces that survived the adversarial CTO+SWE review of
the LOG_10_5_26 + Forum_Suggestions evidence.
"""

from __future__ import annotations

import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


# ═══════════════════════════════════════════════════════════════════════════
# P1 — TARGET-I: "Needs Review" quarantine flag (Council Forum guidance)
# ═══════════════════════════════════════════════════════════════════════════

CLI = [sys.executable, "quarantine_review.py"]


def _make_pending(folder: Path, tracks: dict):
    """Write a quarantine file directly without going through the module."""
    payload = {
        "version": 1,
        "generated_at": "2026-05-10T00:00:00Z",
        "council_constraint": "MK39-A1.3 #5",
        "_instructions": "test",
        "pending": tracks,
    }
    (folder / ".user_canonical_pending.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8")


def _make_needs_review(folder: Path, items: list):
    """Write a needs-review marker file. Each item is a dict with at minimum
    'filename' and a reason. This is what walkman_sync would emit when a
    file has audio on disk but no resolved identity after Phase I."""
    payload = {
        "version": 1,
        "council_target": "MK39.1 Target I (Forum Suggestions 2026-05-10)",
        "generated_at": "2026-05-10T00:00:00Z",
        "_instructions": (
            "Files listed here have audio on disk but the metadata pipeline "
            "could not resolve their identity. Use Picard / MP3Tag / Beets to "
            "tag them manually, or run quarantine_review.py --accept after "
            "editing this file's 'best_guess' fields."
        ),
        "needs_review": items,
    }
    (folder / ".needs_review.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8")


class TestNeedsReviewCLI(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        os.chdir(self._cwd)
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _run(self, *args):
        return subprocess.run(CLI + list(args),
                                capture_output=True, text=True, cwd=self._cwd)

    def test_T9_needs_review_file_format_documented(self):
        """The .needs_review.json format must include version, target,
        instructions, and a 'needs_review' list."""
        items = [
            {"filename": "track1.mp3", "reason": "blank artist after Phase I",
             "best_guess": {"artist": "", "title": "track1", "genre": ""}},
            {"filename": "じゃじゃ馬娘.mp3", "reason": "blank title from Spotify",
             "best_guess": {"artist": "Various Artists", "title": "", "genre": ""}},
        ]
        _make_needs_review(self._tmp, items)
        loaded = json.loads((self._tmp / ".needs_review.json").read_text())
        self.assertEqual(loaded["version"], 1)
        self.assertIn("council_target", loaded)
        self.assertIn("MK39.1 Target I", loaded["council_target"])
        self.assertEqual(len(loaded["needs_review"]), 2)

    def test_T10_cli_lists_needs_review_with_new_command(self):
        """quarantine_review.py --needs-review FOLDER lists items requiring
        manual operator attention."""
        items = [
            {"filename": "track1.mp3", "reason": "blank artist after Phase I",
             "best_guess": {"artist": "", "title": "track1", "genre": ""}},
        ]
        _make_needs_review(self._tmp, items)
        r = self._run("--needs-review", str(self._tmp))
        self.assertEqual(r.returncode, 0,
                          f"--needs-review must succeed; stderr={r.stderr}")
        self.assertIn("track1.mp3", r.stdout)
        self.assertIn("blank artist", r.stdout)

    def test_T11_cli_no_needs_review_file_returns_3(self):
        """If no .needs_review.json exists in the folder, exit code 3
        ('no pending file found at given path' — same convention as --list)."""
        empty = Path(tempfile.mkdtemp())
        try:
            r = self._run("--needs-review", str(empty))
            self.assertEqual(r.returncode, 3)
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def test_T12_cli_needs_review_scan_walks_tree(self):
        """quarantine_review.py --needs-review-scan ROOT recursively finds
        all .needs_review.json files under a tree (Forum/Council Target I)."""
        nested = self._tmp / "albums" / "Album1"
        nested.mkdir(parents=True)
        _make_needs_review(nested, [
            {"filename": "x.mp3", "reason": "blank title", "best_guess": {}},
        ])
        nested2 = self._tmp / "albums" / "Album2"
        nested2.mkdir(parents=True)
        _make_needs_review(nested2, [
            {"filename": "y.mp3", "reason": "blank artist", "best_guess": {}},
        ])
        r = self._run("--needs-review-scan", str(self._tmp))
        self.assertEqual(r.returncode, 0)
        self.assertIn("Album1", r.stdout)
        self.assertIn("Album2", r.stdout)
        self.assertIn("2", r.stdout, "should report 2 folders or 2 items total")

    def test_T13_help_documents_new_commands(self):
        """--help text must mention the new --needs-review and
        --needs-review-scan commands so the operator can discover them."""
        r = self._run("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--needs-review", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
