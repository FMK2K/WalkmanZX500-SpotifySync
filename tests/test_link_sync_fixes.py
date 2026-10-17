"""cont.80 — fixes from the 2026-10-17 Link Sync log (Tems duplicates)."""
import pathlib
import types

import pytest

import device_library as d
import downloader as dl


# ── #1  has_track must see files named "Artist - Album - NN Title" ──────────
def _lib(*files):
    return d.DeviceLibrary.from_scan(
        [{"storage": "SD card", "parts": ["Music", folder], "filename": fn} for folder, fn in files])


def test_canonical_filename_is_found():
    lib = _lib(("Born in the Wild", "Tems - Born in the Wild - 03 Burning.flac"),
               ("Tems - For Broken Ears", "Tems - For Broken Ears - 18 Free Mind.mp3"))
    assert lib.has_track("Tems", "Born in the Wild", "Burning")
    assert lib.has_track_as_flac("Tems", "Born in the Wild", "Burning")
    assert lib.has_track("Tems", "For Broken Ears", "Free Mind")
    # scanned files carry no extension -> conservative "present, skip upgrade"
    # (the album path then skips it instead of downloading a duplicate)
    assert lib.has_track_as_flac("Tems", "For Broken Ears", "Free Mind")
    assert not lib.has_track("Tems", "Born in the Wild", "Wickedest")


@pytest.mark.parametrize("title,fn", [
    ("7 Rings", "Ariana Grande - thank u, next - 10 7 rings.mp3"),     # title starts with a number
    ("23", "Burna Boy - Twice As Tall - 10 23.mp3"),                  # title IS a number
    ("Burning", "03 Burning.flac"),                                    # old bare naming still works
    ("Essence (feat. Tems)", "Wizkid - Made In Lagos - 11 Essence (feat. Tems).mp3"),
    ("Essence", "Wizkid - Made In Lagos - 11 Essence (feat. Tems).mp3"),
])
def test_number_prefixed_variants(title, fn):
    assert _lib(("Album", fn)).has_track("X", "Album", title)


@pytest.mark.parametrize("title,fn", [
    ("Rings", "Ariana Grande - thank u, next - 10 7 rings.mp3"),
    ("Burning", "Tems - Born in the Wild - 03 Burning Man.mp3"),
])
def test_no_new_false_positives(title, fn):
    assert not _lib(("Album", fn)).has_track("X", "Album", title)


# ── #3  a failed quorum in the album path is a failed transfer ───────────────
def test_full_album_counts_quorum_failure_as_failed(monkeypatch, tmp_path):
    import mk37_wiring
    f = tmp_path / "src.mp3"
    f.write_bytes(b"x" * 10)
    track = {"id": "m1", "title": "Interference", "artist": "Tems", "album": "For Broken Ears",
             "album_artist": "Tems", "track_number": 1, "disc_number": 1}
    monkeypatch.setattr(dl.config, "MONOCHROME_ALBUM_FIRST", True, raising=False)
    monkeypatch.setattr(dl, "_monochrome_album_tracklist", lambda *a, **k: ({}, [dict(track)]))
    monkeypatch.setattr(dl, "_download_with_waterfall", lambda *a, **k: ([f], "streamrip"))
    monkeypatch.setattr(dl, "apply_storage_aware_format_fallback", lambda files, t: files)
    monkeypatch.setattr(dl, "_tag_file", lambda p, t: p)
    monkeypatch.setattr(dl._idh, "ensure_writable", lambda p: None)
    monkeypatch.setattr(dl.mtp, "_get_storage_root", lambda *a: None)
    monkeypatch.setattr(dl.mtp, "_navigate", lambda *a, **k: None)
    monkeypatch.setattr(dl.mtp, "_pick_storage_for_file", lambda size: "SD card")
    monkeypatch.setattr(dl.time, "sleep", lambda s: None)
    calls = []
    monkeypatch.setattr(mk37_wiring, "transfer_via_legacy_with_quorum",
                        lambda *a, **k: calls.append(1) or {"completed": False, "reason": "quorum_failed",
                                                             "effective_tier": "UNTRUSTED"})
    added = []
    lib = types.SimpleNamespace(has_track=lambda **k: False, has_track_as_flac=lambda **k: False,
                                add_track=lambda **k: added.append(k))
    import threading
    info = {"album_artist": "Tems", "album_name": "For Broken Ears", "missing_tracks": [track],
            "missing_count": 1}
    ok, bad = dl._download_full_album(info, tmp_path, {}, threading.Lock(), threading.Lock(), lib, None)
    assert (ok, bad) == (0, 1)
    assert len(calls) == dl.MTP_TRANSFER_RETRIES       # retried like the per-track path
    assert not added                                   # not recorded as on-device


# ── #4  closing a GUI viewer mid-run must not stop draining the child ────────
def test_closed_viewer_keeps_draining(monkeypatch):
    main = pytest.importorskip("main")
    tk = main.tk

    class ClosedAfterOpen:          # "$ cmd" header lands, then the user closes it
        n = 0
        def __init__(self, *a, **k): pass
        def pack(self, *a, **k): pass
        def insert(self, *a):
            ClosedAfterOpen.n += 1
            if ClosedAfterOpen.n > 1:
                raise tk.TclError('invalid command name ".!toplevel.!frame.!scrolledtext"')
        def see(self, *a): raise tk.TclError("closed")
        def config(self, **k): raise tk.TclError("closed")

    win = types.SimpleNamespace(title=lambda *a: None, geometry=lambda *a: None,
                                configure=lambda **k: None)
    proc = types.SimpleNamespace(stdout=iter(["a\n", "b\n", "c\n"]), returncode=0, wait=lambda: 0)
    monkeypatch.setattr(main.tk, "Toplevel", lambda *a: win)
    monkeypatch.setattr(main.scrolledtext, "ScrolledText", ClosedAfterOpen)
    monkeypatch.setattr(main._subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(main.threading, "Thread", lambda target, daemon: types.SimpleNamespace(start=target))
    logs = []
    main.App._run_cli_mode(types.SimpleNamespace(_append_log=lambda m, lvl: logs.append(m)),
                           ["run-tool", "x.py"], "T")
    assert ["[T] a", "[T] b", "[T] c"] == [m for m in logs if m in ("[T] a", "[T] b", "[T] c")]
    assert not any("Failed to launch" in m for m in logs)
    assert any("Finished (exit code 0)" in m for m in logs)
