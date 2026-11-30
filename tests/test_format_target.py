import pathlib

import config
import downloader as dl
import format_target as ft
import library_index as li

FLAC24 = {"codec": "flac", "bits": 24, "rate": 96000, "kbps": 2800}
FLAC16 = {"codec": "flac", "bits": 16, "rate": 44100, "kbps": 900}
MP3128 = {"codec": "mp3", "bits": 0, "rate": 44100, "kbps": 128}
MP3320 = {"codec": "mp3", "bits": 0, "rate": 44100, "kbps": 320}


def test_meets_never_accepts_lower_quality():
    assert ft.meets(FLAC24, "hires") and not ft.meets(FLAC16, "hires")
    assert ft.meets(FLAC16, "cd") and not ft.meets(MP3320, "cd")
    assert ft.meets(MP3320, "mp3_320") and not ft.meets(MP3128, "mp3_320")
    assert ft.meets(FLAC16, "mp3_320") and ft.meets(MP3128, "best")


def test_rank_prefers_lossless_then_depth():
    assert ft.rank(FLAC24) > ft.rank(FLAC16) > ft.rank(MP3320) > ft.rank(MP3128)


def test_convert_never_upconverts_lossy(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(b"x")
    assert ft.convert(p, "mp3_320", MP3128) == p and p.exists()
    assert ft.convert(p, "hires", MP3128) == p


def _waterfall(monkeypatch, tmp_path, target, miss, infos):
    """Run the waterfall with fake providers yielding `infos` in order."""
    seq = iter(infos)

    def fake(_artist, _title, out, *_a, **_k):
        (pathlib.Path(out) / "x.flac").write_bytes(b"x")
        return True

    probes = {}

    def fake_collect(d):
        f = next(pathlib.Path(d).glob("x.flac"), None)
        if f and f not in probes:
            probes[f] = next(seq)
        return [f] if f else []

    monkeypatch.setattr(config, "DOWNLOAD_TARGET_FORMAT", target)
    monkeypatch.setattr(config, "DOWNLOAD_ON_MISS", miss)
    monkeypatch.setattr(config, "DOWNLOAD_PROVIDERS", {p: False for p in dl._PROVIDERS} | {"streamrip": True, "ytdlp": True})
    monkeypatch.setattr(config, "PRIMARY_DOWNLOAD_PROVIDER", "streamrip")
    monkeypatch.setattr(dl, "_try_streamrip", fake)
    monkeypatch.setattr(dl, "_try_ytdlp", fake)
    monkeypatch.setattr(dl, "_try_qobuz", fake)
    monkeypatch.setattr(dl, "_collect_downloaded_files", fake_collect)
    monkeypatch.setattr(dl, "_wrong_track_reason", lambda *a: None)
    monkeypatch.setattr(dl, "_fill_missing_meta", lambda *a: None)
    monkeypatch.setattr(dl, "_provider_is_disabled", lambda p: False)
    monkeypatch.setattr(dl.shutil, "which", lambda n: "x")
    monkeypatch.setattr(ft, "probe", lambda f: probes[f])
    monkeypatch.setattr(ft, "convert", lambda f, *_: f)
    monkeypatch.setattr(ft, "qobuz_ready", lambda: True)
    ft.REPORT.clear()
    return dl._download_with_waterfall({"id": "1", "artist": "A", "title": "T"}, tmp_path, {})


def test_qobuz_first_and_stops_on_hit(monkeypatch, tmp_path):
    files, provider = _waterfall(monkeypatch, tmp_path, "hires", "keep", [FLAC24, MP3128])
    assert provider == "qobuz" and ft.REPORT[0][2].startswith("FLAC 24-bit")


def test_miss_keeps_best_result(monkeypatch, tmp_path):
    files, provider = _waterfall(monkeypatch, tmp_path, "hires", "keep", [FLAC16, MP3128, MP3320])
    assert provider == "qobuz" and "(best available)" in ft.REPORT[0][2]


def test_miss_skip_delivers_nothing(monkeypatch, tmp_path):
    files, provider = _waterfall(monkeypatch, tmp_path, "hires", "skip", [FLAC16, MP3128, MP3320])
    assert files == [] and provider is None and "skipped" in ft.REPORT[0][2]


def test_library_views():
    rows = [{"title": "T", "artist": "A", "album": "X", "ext": ".flac", "duration_minsec": "3:00"},
            {"title": "U", "artist": "A", "album": "X", "ext": ".mp3"},
            {"title": "V", "artist": "B", "album": "Y", "ext": ".mp3"}]
    rows[0].update(codec="flac", bits=24, rate=96000)
    assert li.counts(rows) == {"All Songs": 3, "Albums": 2, "Artists": 2, "Hi-Res": 1}
    assert li.albums(rows)[0] == ("X", "A", 2, "FLAC/MP3")
    assert [s[3] for s in li.songs(rows, hires_only=True)] == ["FLAC 24/96"]


def test_dedup_never_flags_same_title_different_track():
    import walkman_dedup as wd

    def f(parts, name):
        return {"storage": "SD card", "parts": parts, "filename": name, "ext": name[-5:] if name.endswith("flac") else ".mp3",
                "track_number": name.split(" - ")[-1].split()[0]}

    keep = ["Music", "Fireboy DML", "Playboy"]
    other = ["Music", "Playboy"]
    files = [f(keep, "Fireboy DML - Playboy - 10 Peru.flac"),
             f(other, "Fireboy Dml - Playboy - 10 Peru.mp3"),
             f(other, "Fireboy Dml - Playboy - 13 Peru.mp3")]
    flagged = wd._pass_format_dominance(files, set(), "artist_title_album", False)
    assert [c.filename for c in flagged] == ["Fireboy Dml - Playboy - 10 Peru.mp3"]


CFG = """[qobuz]
quality = 3
use_auth_token = false
email_or_userid = ""
password_or_token = ""

[tidal]
quality = 3
"""


def test_failed_qobuz_login_saves_nothing(tmp_path, monkeypatch):
    cfg = tmp_path / "config.toml"
    cfg.write_text(CFG, encoding="utf-8")
    monkeypatch.setattr(ft, "_qobuz_config", lambda: cfg)

    def refuse(_):
        raise RuntimeError("401")

    monkeypatch.setattr(ft, "_qobuz_check", refuse)
    ok, msg = ft.qobuz_login("a@b.c", "pw", False)
    assert not ok and cfg.read_text() == CFG and list(tmp_path.iterdir()) == [cfg]

    monkeypatch.setattr(ft, "_qobuz_check", lambda _: "ok")
    assert ft.qobuz_login("123", "tok\\en", True)[0]
    saved = cfg.read_text()
    assert 'email_or_userid = "123"' in saved and "use_auth_token = true" in saved
    assert "tok\\en" in saved and saved.count("quality = 3") == 2


def test_password_is_stored_as_md5_only(tmp_path):
    out = ft._with_qobuz_login(CFG, "a@b.c", "secret", False)
    assert "secret" not in out and "5ebe2294ecd0e0f08eab7690d2a6ee69" in out


def test_trim_keeps_audio_and_never_touches_source(tmp_path):
    import subprocess
    import device_media as dm
    src, out = tmp_path / "a.flac", tmp_path / "b.flac"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4", str(src)],
                   capture_output=True, check=True)
    before = src.read_bytes()
    dm.trim(src, out, dm.parse_time("0:01"), dm.parse_time("3"))
    assert 1.5 < mutagen_length(out) < 2.5 and src.read_bytes() == before
    assert dm.parse_time("1:02:03.5") == 3723.5
    dm.play(src)
    assert dm.is_playing()
    dm.stop()
    assert not dm.is_playing()


def mutagen_length(path):
    import subprocess, sys   # fresh process: another test module stubs mutagen
    out = subprocess.run([sys.executable, "-c", "import mutagen,sys;print(mutagen.File(sys.argv[1]).info.length)", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout)


def test_cover_versions_are_rejected(tmp_path):
    p = tmp_path / "20. Rick Astley - Never Gonna Give You Up (Pianoforte).mp3"
    p.write_bytes(b"")
    assert "Pianoforte" in dl._wrong_track_reason(p, "Rick Astley", "Never Gonna Give You Up", 0)
    q = tmp_path / "Hello (Acoustic).mp3"
    q.write_bytes(b"")
    assert dl._wrong_track_reason(q, "Adele", "Hello (Acoustic)", 0) is None or "version" not in dl._wrong_track_reason(q, "Adele", "Hello (Acoustic)", 0)
