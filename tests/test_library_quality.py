"""Phase 2: header facts (bit depth, sample rate, bitrate, art), their SQLite cache, the
incremental rescan, and the Hi-Res view. No device: ADB pulls are mocked."""
import json
import subprocess

import pytest

import library_index as li
import sync_state
import walkman_tag_scan as wts


def _flac_head(rate, bits, picture=True, pic_len=200_000):
    x = (rate << 44) | ((2 - 1) << 41) | ((bits - 1) << 36) | 1_000_000
    si = bytes(10) + x.to_bytes(8, "big") + bytes(16)                   # 34-byte STREAMINFO
    blocks = bytes([0x00]) + len(si).to_bytes(3, "big") + si
    if picture:   # cover block that runs past the end of the pulled head
        blocks += bytes([0x86]) + pic_len.to_bytes(3, "big") + b"\xff\xd8" + bytes(100)
    else:
        blocks = bytes([0x80]) + blocks[1:]
    return b"fLaC" + blocks


@pytest.mark.parametrize("rate,bits", [(96000, 24), (44100, 16), (192000, 24)])
def test_flac_header_from_truncated_head(tmp_path, rate, bits):
    p = tmp_path / "a.flac"
    p.write_bytes(_flac_head(rate, bits))
    assert wts.audio_info(str(p), ".flac") == {"codec": "flac", "bits": bits, "rate": rate, "bitrate": None}
    assert wts._flac_header(str(p))["has_apic"] is True
    p.write_bytes(_flac_head(rate, bits, picture=False))
    assert wts._flac_header(str(p))["has_apic"] is False


def test_mp3_bitrate_from_head(tmp_path):
    src = tmp_path / "s.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-b:a", "320k", str(src)], capture_output=True, check=True)
    head = tmp_path / "h.mp3"
    head.write_bytes(src.read_bytes()[:64 * 1024])
    info = wts.audio_info(str(head), ".mp3")
    assert abs(info["bitrate"] - 320000) < 1000 and info["rate"] == 44100


def test_media_info_roundtrip(tmp_path):
    db = tmp_path / "s.db"
    assert sync_state.load_media_info(db) == {}
    sync_state.save_media_info([{"path": "/a", "size": 1, "mtime": 2, "codec": "flac", "bits": 24,
                                 "rate": 96000, "bitrate": None, "has_art": 1, "scanned_at": 3}], db)
    assert sync_state.load_media_info(db)["/a"]["bits"] == 24


def _snap(n, size=1000):
    return [{"_id": str(i), "_data": f"/storage/sd/Music/A/t{i}.flac", "ext": ".flac", "storage": "sd",
             "duration": "200000", "_size": str(size), "date_modified": "1700000000"} for i in range(n)]


def test_incremental_rescan_reads_only_changed_files(tmp_path, monkeypatch):
    snap, out, db = tmp_path / "snap.json", tmp_path / "tags.json", tmp_path / "s.db"
    monkeypatch.setattr(wts, "SNAPSHOT", snap)
    monkeypatch.setattr(wts, "OUT", out)
    monkeypatch.setattr(wts, "DB", db)
    monkeypatch.setattr(li, "THUMBS", tmp_path / "thumbs")
    seen = []

    def fake_scan(t, d):
        seen.append(t["_data"])
        return t["_data"], {"has_apic": True, "codec": "flac", "bits": 24, "rate": 96000, "issues": []}
    monkeypatch.setattr(wts, "scan_track", fake_scan)

    rows = _snap(5)
    snap.write_text(json.dumps(rows), encoding="utf-8")
    wts.main([])
    assert len(seen) == 5 and len(sync_state.load_media_info(db)) == 5

    seen.clear()
    wts.main([])
    assert seen == [rows[0]["_data"]]                   # album has no cover cached yet: one pull
    th = li.thumb_path(rows[0]["_data"])
    th.parent.mkdir(parents=True)
    th.write_bytes(b"jpg")

    seen.clear()
    wts.main([])
    assert seen == []                                   # nothing changed: no device reads

    rows[2]["_size"] = "2000"
    snap.write_text(json.dumps(rows), encoding="utf-8")
    wts.main([])
    assert seen == [rows[2]["_data"]]
    assert sync_state.load_media_info(db)[rows[2]["_data"]]["size"] == 2000
    assert len(json.loads(out.read_text(encoding="utf-8"))) == 5

    seen.clear()
    wts.main(["--full", "--limit", "2"])                # timing-test mode
    assert len(seen) == 2


def test_thumb_from_truncated_flac_head(tmp_path, monkeypatch):
    import io
    import mutagen.flac
    from PIL import Image
    monkeypatch.setattr(li, "THUMBS", tmp_path / "thumbs")
    buf = io.BytesIO()
    Image.new("RGB", (600, 600), (200, 30, 30)).save(buf, "JPEG")
    pic = mutagen.flac.Picture()
    pic.type, pic.mime, pic.data = 3, "image/jpeg", buf.getvalue()
    block = pic.write()
    x = (96000 << 44) | (1 << 41) | (23 << 36) | 1_000_000
    si = bytes(10) + x.to_bytes(8, "big") + bytes(16)
    data = b"fLaC" + bytes([0]) + len(si).to_bytes(3, "big") + si + bytes([0x86]) + len(block).to_bytes(3, "big") + block
    p = tmp_path / "h.flac"
    p.write_bytes(data)
    wts.save_thumb(str(p), ".flac", "/storage/sd/Music/A/01.flac")
    th = li.thumb_path("/storage/sd/Music/A/01.flac")
    assert Image.open(th).size == (160, 160)
    assert li.thumb_path("/storage/sd/Music/A/02.flac") == th          # one cover per album folder
    p.write_bytes(_flac_head(96000, 24, picture=False))
    wts.save_thumb(str(p), ".flac", "/storage/sd/Music/B/01.flac")
    assert li.thumb_path("/storage/sd/Music/B/01.flac").with_suffix(".none").exists()


def test_memberships_search_inspect(tmp_path, monkeypatch):
    plan = {"favorites": {"resolved": [{"device": {"storage": "SD card", "parts": ["Music", "A"],
                                                   "filename": "01.flac"}}]},
            "playlists": {"Chill": {"resolved": [{"device": {"storage": "SD card", "parts": ["Music", "A"],
                                                             "filename": "01.flac"}}]}}}
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    monkeypatch.setattr(li, "PLAN", tmp_path / "plan.json")
    m = li.memberships()
    r = {"_data": "/storage/4A21-0000/Music/A/01.flac", "title": "Song", "artist": "Art", "album": "Alb",
         "ext": ".flac", "codec": "flac", "bits": 24, "rate": 96000, "storage": "sd", "has_art": 1}
    d = dict(li.inspect(r, m))
    assert d["Favorite"] == "yes" and d["Playlists"] == "Chill" and d["Format"] == "FLAC 24/96  (Hi-Res)"
    assert li.device_key("/storage/emulated/0/Music/x.mp3") == "Internal shared storage/Music/x.mp3"
    assert [h[0] for h in li.search([r], "art")] == ["Artist", "Album"]
    assert li.search([r], "song")[0] == ("Song", "Song", "Art · Alb")
    assert li.album_tiles([r]) == [("Alb", "Art", 1, "FLAC", r["_data"])]
    a = dict(li.inspect_album([r], "Alb", "Art", m))
    assert a["Favorites"] == 1 and a["Hi-Res tracks"] == 1 and a["Playlists"] == "Chill"


def test_cassette_identity_matches_java():
    assert li._java_hash("hello") == 99162322                       # "hello".hashCode()
    assert li._java_hash("é") == 233 and li._java_hash("ab") == 3105
    assert abs(li._java_next_float(42) - 0.7275637) < 1e-6        # new Random(42).nextFloat()
    tint, alpha = li.cassette_identity("A|B")
    assert tint == "#9aa3ac" and 0.66 <= alpha <= 0.90             # no cover -> Hi-Fi Silver


def test_cassette_tint_from_cover(tmp_path):
    from PIL import Image
    p = tmp_path / "c.jpg"
    img = Image.new("RGB", (160, 160), (128, 128, 128))
    img.paste((200, 40, 40), (0, 0, 160, 80))
    img.save(p)
    tint, _ = li.cassette_identity("x|y", p)
    r, g, b = (int(tint[i:i + 2], 16) for i in (1, 3, 5))
    assert r > 150 and g < 90 and b < 90                            # picks the saturated red


def test_skin_index_build():
    import walkman_skin_index as wsi
    rows = [{"_data": "/storage/4A21-0000/Music/A/1.flac", "artist": "Art", "title": "Song",
             "ext": ".flac", "codec": "flac", "bits": 24, "rate": 96000}]
    idx = wsi.build(rows, {"SD card/Music/A/1.flac": {"favorite": True, "playlists": ["Mix"]}})
    assert idx == {"art|song": {"q": "FLAC 24/96", "hr": True, "fav": True, "pl": ["Mix"]}}


def test_hires_rule():
    assert li.is_hires({"ext": ".flac", "codec": "flac", "bits": 24, "rate": 44100})
    assert li.is_hires({"ext": ".flac", "codec": "flac", "bits": 16, "rate": 96000})
    assert not li.is_hires({"ext": ".flac", "codec": "flac", "bits": 16, "rate": 44100})
    assert not li.is_hires({"ext": ".flac"})                                   # not scanned yet
    assert not li.is_hires({"ext": ".m4a", "codec": "mp4a.40.2", "bits": 24, "rate": 96000})
    assert li.is_hires({"ext": ".m4a", "codec": "alac", "bits": 24, "rate": 48000})
    assert li.quality({"bitrate": 319_600}) == "320k"
    assert li.quality({"bits": 24, "rate": 88200}) == "24/88.2"


def test_load_merges_media_info(tmp_path, monkeypatch):
    snap, db = tmp_path / "snap.json", tmp_path / "s.db"
    snap.write_text(json.dumps(_snap(2)), encoding="utf-8")
    sync_state.save_media_info([{"path": "/storage/sd/Music/A/t0.flac", "codec": "flac", "bits": 24,
                                 "rate": 96000, "has_art": 1}], db)
    monkeypatch.setattr(li, "SNAPSHOT", snap)
    monkeypatch.setattr(sync_state, "_media_path", lambda d=None: db)
    rows = li.load()
    assert li.counts(rows)["Hi-Res"] == 1 and li.scanned(rows) == 1
