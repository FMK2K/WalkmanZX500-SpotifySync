"""Task 44: duration-aware has_track()."""
import device_library as dl

FILES = [{"storage": "SD card", "parts": ["Music", "Travis Scott - Rodeo"],
          "filename": "03 - Antidote.flac"}]


def _lib():
    return dl.DeviceLibrary.from_scan(FILES)


def test_find_title_file_returns_real_filename():
    entry = _lib()._find_best_entry("Travis Scott", "Rodeo")
    assert entry.find_title_file("Antidote") == "03 - Antidote.flac"


def test_no_duration_is_text_only(monkeypatch):
    monkeypatch.setattr(dl, "_device_file_duration_ok",
                        lambda *a: (_ for _ in ()).throw(AssertionError("pulled")))
    assert _lib().has_track("Travis Scott", "Rodeo", "Antidote")


def test_duration_match_and_mismatch(monkeypatch):
    seen = []
    monkeypatch.setattr(dl, "_device_file_duration_ok",
                        lambda e, fn, s: seen.append((fn, s)) or s < 300)
    lib = _lib()
    assert lib.has_track("Travis Scott", "Rodeo", "Antidote", expected_duration_s=262)
    assert not lib.has_track("Travis Scott", "Rodeo", "Antidote", expected_duration_s=400)
    assert seen[0] == ("03 - Antidote.flac", 262)


def test_tolerance_and_fail_open():
    assert dl._duration_matches(262.0, 268_000)        # within 10s
    assert not dl._duration_matches(200.0, 262_000)    # 62s off
    assert dl._duration_matches(None, 262_000)         # unknown -> open
    assert dl._duration_matches(100.0, 0)


def test_cache_roundtrip_keeps_filename_and_old_cache_is_text_only(tmp_path, monkeypatch):
    p = tmp_path / "c.json"
    _lib().save(p)
    entry = dl.DeviceLibrary.load(p)._find_best_entry("Travis Scott", "Rodeo")
    assert entry.find_title_file("Antidote") == "03 - Antidote.flac"

    # pre-Task-44 cache: no "_file" -> no filename known -> no pull, text match stands
    import json
    recs = json.loads(p.read_text(encoding="utf-8"))
    for r in recs:
        r.pop("_file")
    p.write_text(json.dumps(recs), encoding="utf-8")
    old = dl.DeviceLibrary.load(p)
    monkeypatch.setattr(dl, "_device_file_duration_ok", lambda *a: False)
    assert old._find_best_entry("Travis Scott", "Rodeo").find_title_file("Antidote") is None
    assert old.has_track("Travis Scott", "Rodeo", "Antidote", expected_duration_s=999)
