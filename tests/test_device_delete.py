"""device_delete: guards, soft/hard commands and journal. ADB is mocked; nothing touches a device."""
import json
from unittest import mock

import pytest

import device_delete as dd
import walkman_dedup as wd

SD = "/storage/4A21-0000"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "JOURNAL", tmp_path / "j.jsonl")
    monkeypatch.setattr(wd, "_load_favplaylist_protected_paths", lambda: {"SD card/Music/Fav/Album/01 Star.flac"})
    sent = []
    monkeypatch.setattr(dd.adb, "_adb_cmd", lambda args, check=False: sent.append(args[-1]) or "DEL_OK")
    return sent, tmp_path / "j.jsonl"


def _rows(j):
    return [json.loads(line) for line in j.read_text(encoding="utf-8").splitlines()]


def test_soft_moves_into_deleted_mirror(env):
    sent, j = env
    assert dd.delete(f"{SD}/Music/A/B/01 X.mp3", reason="t")
    assert f"mv -f '{SD}/Music/A/B/01 X.mp3' '{SD}/Music/.deleted/A/B/01 X.mp3'" in sent[0]
    assert "mkdir -p '/storage/4A21-0000/Music/.deleted/A/B'" in sent[0]
    assert _rows(j)[0]["result"] == "DEL_OK" and _rows(j)[0]["mode"] == "soft"


def test_hard_is_rm_f_with_quoting(env):
    sent, _ = env
    assert dd.delete("/storage/emulated/0/Music/A/Don't Stop.mp3", reason="t", hard=True)
    assert "rm -f '/storage/emulated/0/Music/A/Don'\\''t Stop.mp3'" in sent[0]
    assert "if [ -d " in sent[0]          # directories are never removed


@pytest.mark.parametrize("bad", ["", "Music/A/x.mp3", "/storage/4A21-0000", f"{SD}/Music/", f"{SD}/Music/../x.mp3", "/data/x"])
def test_refuses_non_file_paths(env, bad):
    sent, j = env
    assert dd.delete(bad, reason="t", hard=True) is False
    assert sent == [] and _rows(j)[0]["result"] == "refused"


def test_protects_favorites_unless_allowed(env):
    sent, j = env
    fav = f"{SD}/Music/Fav/Album/01 Star.flac"
    assert dd.delete(fav, reason="t", hard=True) is False and sent == []
    assert dd.delete(fav, reason="t", hard=True, allow_protected=True) and len(sent) == 1


def test_protects_just_written(env):
    sent, _ = env
    with mock.patch.object(wd, "_PROTECTED_PATHS", {"Internal shared storage/Music/New/x.flac"}):
        assert dd.delete("/storage/emulated/0/Music/New/x.flac", reason="t") is False
    assert sent == []


def test_already_trashed_needs_hard(env):
    sent, _ = env
    p = f"{SD}/Music/.deleted/A/x.mp3"
    assert dd.delete(p, reason="t") is False
    assert dd.delete(p, reason="t", hard=True) and "rm -f" in sent[0]


def test_result_parsing(env, monkeypatch):
    _, j = env
    for out, ok in (("ABSENT", True), ("IS_DIR", False), ("", False)):
        monkeypatch.setattr(dd.adb, "_adb_cmd", lambda args, check=False, o=out: o)
        assert dd.delete(f"{SD}/Music/A/x.mp3", reason="t", hard=True) is ok
    assert [r["result"] for r in _rows(j)] == ["ABSENT", "IS_DIR", "failed"]
