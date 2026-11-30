"""Phase 4: tag sheet + playlist/favorites plan edits. Local files only; no device."""
import io
import json
import subprocess

import pytest

import plan_edit as pe
import tag_edit as te


def _make(tmp_path, ext):
    p = tmp_path / f"t{ext}"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-metadata", "title=Old", "-metadata", "genre=Rock", str(p)], capture_output=True, check=True)
    return p


def _jpeg():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (900, 900), (10, 120, 200)).save(b, "PNG")      # PNG in: must come out baseline JPEG
    return b.getvalue()


@pytest.mark.parametrize("ext", [".mp3", ".flac", ".m4a"])
def test_edit_keeps_genre_unless_asked(tmp_path, ext):
    p = _make(tmp_path, ext)
    w = te.apply(p, {"title": "New", "genre": "Jazz", "tracknumber": "3/10"})
    assert w == {"title": "New", "tracknumber": "3/10"}
    t = te.read_tags(p)
    assert t["title"] == "New" and t["genre"] == "Rock" and t["tracknumber"].startswith("3")
    te.apply(p, {"genre": "Jazz"}, overwrite_genre=True)
    assert te.read_tags(p)["genre"] == "Jazz"


def test_empty_genre_is_filled(tmp_path):
    p = _make(tmp_path, ".flac")
    te.apply(p, {"genre": ""}, overwrite_genre=True)
    assert te.apply(p, {"genre": "Soul"}) == {"genre": "Soul"}


def test_mp3_stays_id3_v23_with_baseline_cover(tmp_path):
    from mutagen.id3 import ID3
    p = _make(tmp_path, ".mp3")
    te.apply(p, {"album": "A"}, cover=_jpeg())
    id3 = ID3(p)
    assert id3.version[:2] == (2, 3)
    apic = id3.getall("APIC")[0]
    assert apic.mime == "image/jpeg" and apic.data[:2] == b"\xff\xd8"


@pytest.mark.parametrize("ext", [".flac", ".m4a"])
def test_cover_other_formats(tmp_path, ext):
    import mutagen
    p = _make(tmp_path, ext)
    te.apply(p, {}, cover=_jpeg())
    f = mutagen.File(p)
    data = f.pictures[0].data if ext == ".flac" else bytes(f.tags["covr"][0])
    assert data[:2] == b"\xff\xd8"


def test_device_target_and_album_changes():
    assert te.device_target("/storage/4A21-0000/Music/A B/x.flac") == ("SD card", ["Music", "A B"], "x.flac")
    assert te.device_target("/storage/emulated/0/Music/A/y.mp3") == ("Internal shared storage", ["Music", "A"], "y.mp3")
    rows = [{"_data": "/a"}, {"_data": "/b"}]
    ch = te.album_changes(rows, {"album": "X", "title": "never shared"}, renumber=True)
    assert ch == [("/a", {"album": "X", "tracknumber": "1/2"}), ("/b", {"album": "X", "tracknumber": "2/2"})]


def test_playlist_and_favorites_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(pe, "PLAN", tmp_path / "plan.json")
    r1 = {"_data": "/storage/4A21-0000/Music/A/1.flac", "title": "One", "artist": "X"}
    r2 = {"_data": "/storage/emulated/0/Music/B/2.mp3", "title": "Two", "artist": "Y"}
    plan = pe.load()
    pe.add(plan, "Mix", [r1, r2, r1])
    lst = pe.tracks(plan, "Mix")
    assert pe.dedupe(lst) == 1 and [e["title"] for e in lst] == ["One", "Two"]
    pe.move(lst, 1, 0)
    assert [e["title"] for e in lst] == ["Two", "One"]
    assert pe.queue_favorite(plan, r1) and not pe.queue_favorite(plan, r1)
    pe.save(plan)
    again = pe.load()
    assert again["playlists"]["Mix"]["resolved_count"] == 2 and pe.is_favorite(again, r1)
    assert pe.unqueue_favorite(again, r1) and not pe.is_favorite(again, r1)
    pe.save(again)
    assert (tmp_path / "plan.json.bak").exists()
    import walkman_playlist_import as wpi
    assert wpi.build_m3u8(lst).splitlines()[1:] == ["B/2.mp3", "A/1.flac"]
