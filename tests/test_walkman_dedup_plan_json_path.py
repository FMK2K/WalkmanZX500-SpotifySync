import json
import os

import walkman_dedup as wd


def test_write_dedup_plan_json_lands_in_base_dir_not_cwd(tmp_path, monkeypatch):
    # 2026-10-13 regression: _write_dedup_plan_json() used to write to
    # Path("./.dedup_plan.json") -- relative to the process's CWD -- instead
    # of config.BASE_DIR like its sibling journal_path does. Every real
    # caller runs with cwd=config.SRC_DIR (spiral_orchestrator._run_tool),
    # so walkman_fav_upgrade.py (which reads from BASE_DIR/state) could
    # never find the file a scan had just written.
    other_cwd = tmp_path / "not_base_dir"
    other_cwd.mkdir()
    base_dir = tmp_path / "state"
    base_dir.mkdir()

    monkeypatch.setattr(wd.config, "BASE_DIR", base_dir, raising=False)
    monkeypatch.chdir(other_cwd)

    engine = wd.DedupEngine(storages=[])
    cand = wd.DedupCandidate(
        storage="SD card", parts=["Music", "Artist - Album"], filename="01 Song.mp3",
        ext=".mp3", size=1234, reason="inferior_format", superior_path="SD card/.../Song.flac",
    )
    plan = wd.DedupPlan(candidates=[cand], scan_total=2, summary={})

    engine._write_dedup_plan_json(plan, delete_mode="hard", dry_run=True)

    expected = base_dir / ".dedup_plan.json"
    assert expected.exists(), "plan json should land in config.BASE_DIR"
    assert not (other_cwd / ".dedup_plan.json").exists(), "must NOT land in the process cwd"

    data = json.loads(expected.read_text(encoding="utf-8"))
    assert data["total_planned"] == 1
    assert data["candidates"][0]["reason"] == "inferior_format"
