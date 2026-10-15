import json

import walkman_fav_upgrade as fu


def test_main_fails_gracefully_when_plan_missing(tmp_path, monkeypatch, capsys):
    # 2026-10-13 regression: main() used to read PLAN unconditionally,
    # crashing with a raw FileNotFoundError traceback when
    # favorites_playlists_plan.json didn't exist yet (confirmed live --
    # that file is only built by a LATER pipeline stage). Must now fail
    # the same graceful way the pre-existing DEDUP_PLAN check does.
    dedup_plan = tmp_path / ".dedup_plan.json"
    dedup_plan.write_text(json.dumps({"candidates": []}), encoding="utf-8")
    monkeypatch.setattr(fu, "DEDUP_PLAN", dedup_plan)
    monkeypatch.setattr(fu, "PLAN", tmp_path / "favorites_playlists_plan.json")
    monkeypatch.setattr(fu.sys, "argv", ["walkman_fav_upgrade.py"])

    rc = fu.main()
    assert rc == 1
    out = capsys.readouterr().out
    assert "favorites_playlists_plan.json" in out
    assert "build-favorites-playlists-plan" in out
