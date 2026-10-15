import json

import walkman_dedup as wd


def _write_snapshot(tmp_path, rows):
    p = tmp_path / "walkman_snapshot.json"
    p.write_text(json.dumps(rows), encoding="utf-8")
    return p


def test_build_delete_list_prefers_m4a_over_wav(tmp_path):
    # 2026-10-12 regression test: build_delete_list_from_snapshot() used to
    # carry its own stale FORMAT_RANK dict that ranked wav 2nd-best (above
    # m4a/mp3), backwards from the module's own corrected codec hierarchy
    # (_format_rank/_FORMAT_PREFERENCE) which ranks wav WORST. A wav+m4a
    # duplicate pair must keep the m4a, not the wav.
    rows = [
        {"cache_key": "artist|title", "_data": "/a.wav", "ext": ".wav",
         "duration": 200, "storage": "sd"},
        {"cache_key": "artist|title", "_data": "/a.m4a", "ext": ".m4a",
         "duration": 200, "storage": "sd"},
    ]
    snap = _write_snapshot(tmp_path, rows)
    to_delete = wd.build_delete_list_from_snapshot(snap)
    deleted_paths = {d["_data"] for d in to_delete}
    assert deleted_paths == {"/a.wav"}, "the wav should be flagged, not the m4a"


def test_build_delete_list_prefers_ogg_over_mp3(tmp_path):
    # Same bug, second symptom: the stale table ranked mp3 above ogg;
    # the corrected hierarchy ranks ogg above mp3.
    rows = [
        {"cache_key": "artist|title2", "_data": "/b.mp3", "ext": ".mp3",
         "duration": 200, "storage": "sd"},
        {"cache_key": "artist|title2", "_data": "/b.ogg", "ext": ".ogg",
         "duration": 200, "storage": "sd"},
    ]
    snap = _write_snapshot(tmp_path, rows)
    to_delete = wd.build_delete_list_from_snapshot(snap)
    deleted_paths = {d["_data"] for d in to_delete}
    assert deleted_paths == {"/b.mp3"}, "the mp3 should be flagged, not the ogg"


def test_build_delete_list_still_prefers_flac_over_everything(tmp_path):
    rows = [
        {"cache_key": "artist|title3", "_data": "/c.flac", "ext": ".flac",
         "duration": 200, "storage": "sd"},
        {"cache_key": "artist|title3", "_data": "/c.wav", "ext": ".wav",
         "duration": 200, "storage": "sd"},
    ]
    snap = _write_snapshot(tmp_path, rows)
    to_delete = wd.build_delete_list_from_snapshot(snap)
    deleted_paths = {d["_data"] for d in to_delete}
    assert deleted_paths == {"/c.wav"}
