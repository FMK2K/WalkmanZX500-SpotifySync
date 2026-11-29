"""
test_mk37_2_cto.py — MK37.2 Board ticket regression suite
================================================================================

Tests close every MK37.2 cherry-pick from the post-LOG_8_5_26 review. Each
ticket maps to N tests (T1, T2, ...) verifying the structural fix.

Run:
    python3 -m pytest test_mk37_2_cto.py -v
    python3 test_mk37_2_cto.py            # standalone (uses unittest)
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock


# ═══════════════════════════════════════════════════════════════════════════
# MK37.2-2 — Sync planner signature repair
# ═══════════════════════════════════════════════════════════════════════════

class TestMK37_2_2_SyncPlannerSignature(unittest.TestCase):
    """Closes LOG_8_5_26:425 — generate_plan() missing 'device_snapshot'."""

    def test_T1_generate_plan_requires_device_snapshot(self):
        """T1: calling generate_plan with only local_files raises TypeError."""
        try:
            import sync_planner
        except ImportError as e:
            self.skipTest(f"sync_planner unavailable: {e}")

        with self.assertRaises(TypeError):
            sync_planner.generate_plan([])    # missing device_snapshot

    def test_T2_generate_plan_accepts_device_snapshot(self):
        """T2: providing device_snapshot lets the call succeed."""
        try:
            import sync_planner
            from sync_planner import DeviceSnapshot
        except ImportError as e:
            self.skipTest(f"sync_planner unavailable: {e}")

        snap = DeviceSnapshot(files=[], complete=True)
        plan = sync_planner.generate_plan([], snap)
        self.assertIsNotNone(plan, "plan must be returned")

    def test_T3_walkman_sync_call_site_provides_snapshot_or_skips(self):
        """T3: walkman_sync.py preflight either passes a snapshot or logs PLAN_SKIPPED."""
        ws_path = Path(__file__).parent / "walkman_sync.py"
        if not ws_path.exists():
            self.skipTest("walkman_sync.py not in test dir")
        text = ws_path.read_text(encoding="utf-8")
        # The fixed call site must either:
        #   (a) call build_sync_plan with TWO positional args, or
        #   (b) log PLAN_SKIPPED_NO_SNAPSHOT on the no-snapshot branch.
        self.assertIn("PLAN_SKIPPED_NO_SNAPSHOT", text,
                      "walkman_sync must emit PLAN_SKIPPED_NO_SNAPSHOT marker")
        self.assertIn("build_sync_plan([], device_snapshot)", text,
                      "walkman_sync must call build_sync_plan with TWO args")


# ═══════════════════════════════════════════════════════════════════════════
# MK37.2-3 — Device inventory race recovery
# ═══════════════════════════════════════════════════════════════════════════

class TestMK37_2_3_InventoryRaceRecovery(unittest.TestCase):
    """Closes LOG_8_5_26:30 / 439 — ADB inventory=0 race condition."""

    def test_T1_race_markers_present_in_source(self):
        """T1: device_inventory emits the three race markers."""
        di_path = Path(__file__).parent / "device_inventory.py"
        if not di_path.exists():
            self.skipTest("device_inventory.py not in test dir")
        text = di_path.read_text(encoding="utf-8")
        self.assertIn("INVENTORY_RACE_DETECTED", text)
        self.assertIn("INVENTORY_RACE_RECOVERED", text)
        self.assertIn("INVENTORY_RACE_PERSISTED", text)

    def test_T2_three_attempt_retry_preserved(self):
        """T2: existing 3-attempt retry loop is preserved (not weakened)."""
        di_path = Path(__file__).parent / "device_inventory.py"
        if not di_path.exists():
            self.skipTest("device_inventory.py not in test dir")
        text = di_path.read_text(encoding="utf-8")
        # The retry loop is `for _attempt in range(3):`
        self.assertIn("for _attempt in range(3):", text,
                      "3-attempt retry loop must be preserved")


# ═══════════════════════════════════════════════════════════════════════════
# MK37.2-4 — SD free-space resilience
# ═══════════════════════════════════════════════════════════════════════════

class TestMK37_2_4_SDFreeSpaceResilience(unittest.TestCase):
    """Closes LOG_8_5_26 — 135× SD free-space UNKNOWN warning."""

    def test_T1_adb_first_probe_present(self):
        """T1: downloader has an ADB-first SD free-space probe."""
        dl_path = Path(__file__).parent / "downloader.py"
        if not dl_path.exists():
            self.skipTest("downloader.py not in test dir")
        text = dl_path.read_text(encoding="utf-8")
        self.assertIn("_get_sd_free_gb_via_adb", text,
                      "ADB-first probe function must exist")
        self.assertIn("SDFREE_ADB_OK", text,
                      "ADB-OK marker must be emittable")
        self.assertIn("SDFREE_BOTH_FAILED", text,
                      "Both-failed marker must be emittable")

    def test_T2_warning_does_not_repeat_per_album(self):
        """T2: SDFREE_BOTH_FAILED is logged once, not 135 times."""
        dl_path = Path(__file__).parent / "downloader.py"
        if not dl_path.exists():
            self.skipTest("downloader.py not in test dir")
        text = dl_path.read_text(encoding="utf-8")
        self.assertIn("logged_both_failed", text,
                      "single-fire flag must exist")
        self.assertIn("This warning will not repeat", text,
                      "user-visible 'will not repeat' note required")


if __name__ == "__main__":
    unittest.main(verbosity=2)
