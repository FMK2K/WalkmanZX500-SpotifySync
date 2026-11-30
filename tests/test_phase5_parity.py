"""Phase 5: lyrics fallback + timing offset, backup scope + restore space check, trim preview span."""
from unittest import mock

import device_media
import lyrics_fetch as lf
import walkman_backup as wb


def test_shift_lrc():
    lrc = "[00:01.50]a\n[01:59.90]b\n[ti:x]"
    assert lf.shift_lrc(lrc, 600) == "[00:02.10]a\n[02:00.50]b\n[ti:x]"
    assert lf.shift_lrc(lrc, -5000).startswith("[00:00.00]a")
    assert lf.shift_lrc(lrc, 0) == lrc


def _resp(code, data):
    return mock.Mock(status_code=code, json=lambda: data)


def test_lyrics_ovh_fallback_after_lrclib_miss():
    with mock.patch("requests.get", side_effect=[_resp(404, {}), _resp(200, {"lyrics": "la la"})]) as g:
        r = lf.fetch_synced_lyrics("Song", "AC/DC", force=True)
    assert r.plain == "la la" and r.source == "lyrics.ovh" and not r.synced
    assert "AC%2FDC" in g.call_args_list[1].args[0]


def test_lrclib_hit_skips_fallback():
    with mock.patch("requests.get", return_value=_resp(200, {"syncedLyrics": "[00:01.00]x"})) as g:
        r = lf.fetch_synced_lyrics("Song", "Artist", force=True)
    assert r.source == "lrclib" and g.call_count == 1


def test_both_miss_returns_none():
    with mock.patch("requests.get", return_value=_resp(404, {})):
        assert lf.fetch_synced_lyrics("Song", "Artist", force=True) is None


def test_backup_scope_only():
    assert wb._is_in_scope("/x/Music/Sade/Love Deluxe/01.flac", "full", "sade")
    assert not wb._is_in_scope("/x/Music/Adele/25/01.flac", "full", "sade")
    assert not wb._is_in_scope("/x/Music/Sade/a.flac", "playlists", "sade")
    assert wb._is_in_scope("/x/Music/Sade.m3u8", "playlists", "")


def test_restore_refuses_when_space_is_short(tmp_path, monkeypatch, capsys):
    (tmp_path / "sd" / "A").mkdir(parents=True)
    (tmp_path / "sd" / "A" / "big.flac").write_bytes(b"x" * 1000)
    monkeypatch.setattr(wb, "_roots", lambda: {"sd": "/storage/X/Music"})
    monkeypatch.setattr(wb, "_device_files", lambda root: [])
    monkeypatch.setattr(wb, "_free_bytes", lambda root: 100)
    pushed = []
    monkeypatch.setattr(wb.device_inventory, "_run_adb", lambda *a, **k: pushed.append(a))
    assert wb.restore(tmp_path, execute=True) == 1 and pushed == []
    assert "NOT ENOUGH SPACE" in capsys.readouterr().out


def test_play_span(monkeypatch):
    seen = {}
    monkeypatch.setattr(device_media.subprocess, "Popen", lambda cmd, **k: seen.setdefault("cmd", cmd))
    monkeypatch.setattr(device_media, "_player", None)
    device_media.play("a.flac", 30, 45)
    assert seen["cmd"][-5:] == ["-ss", "30", "-t", "15", "a.flac"]
