"""Task 47 — every download gets complete tags; existing values never overwritten."""
import pathlib
import types

import pytest

import downloader as dl
import catalog_fill_download as cf

TONITE = "The Tonite Show with Freddie Gibbs and The Worlds Freshest"
TONITE_META = {"year": "2014", "cover": "https://cdn/x.jpg", "genre": "Rap/Hip Hop",
               "tracks": [("I Be On My Grind", 9, 1), ("Outro", 10, 1)]}


@pytest.fixture
def env(monkeypatch):
    """Mock Deezer, the file's own tags and the genre graph; return a setter."""
    state = {"meta": TONITE_META, "tags": {}, "modal": ""}
    monkeypatch.setattr(dl, "_deezer_album_meta", lambda a, b: state["meta"])
    monkeypatch.setattr(dl, "MutagenFile", lambda *a, **k: state["tags"])
    monkeypatch.setattr(dl, "_artist_modal_genre", lambda a: state["modal"])
    return state


def _thin(title="Outro", album=TONITE, artist="Freddie Gibbs"):
    return cf._mk_track(artist, title, album)


def test_mk_track_no_longer_hardcodes_track_one():
    t = _thin()
    assert "track_number" not in t and "disc_number" not in t


def test_fills_from_intended_album(env):
    t = _thin()
    dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t["track_number"] == 10 and t["disc_number"] == 1
    assert t["release_year"] == "2014" and t["album_image"] == "https://cdn/x.jpg"
    assert dl._track_filename(t).startswith("Freddie Gibbs - The Tonite Show") \
        and " - 10 Outro" in dl._track_filename(t)


def test_genre_prefers_library_modal_then_file_then_deezer(env):
    env["modal"] = "Boom Bap"
    env["tags"] = {"genre": ["Rap/Hip Hop"]}
    t = _thin(); dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t["genre"] == "Boom Bap"
    env["modal"] = ""
    t = _thin(); dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t["genre"] == "Hip-Hop"               # file's own tag, library vocabulary
    env["tags"] = {}
    env["meta"] = dict(TONITE_META, genre="African Music")
    t = _thin(); dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t["genre"] == "Afropop"                # Deezer album genre, normalized


def test_falls_back_to_file_tags_when_album_unknown(env):
    env["meta"] = {}
    env["tags"] = {"tracknumber": ["7/12"], "discnumber": ["2/2"], "date": ["2019-05-17"]}
    t = _thin(title="Something")
    dl._fill_missing_meta(t, pathlib.Path("x.flac"))
    assert (t["track_number"], t["disc_number"], t["release_year"]) == ("7", "2", "2019")


def test_title_not_on_album_uses_file_tag(env):
    env["tags"] = {"tracknumber": ["4"]}
    t = _thin(title="Not On This Album")
    dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t["track_number"] == "4" and t["release_year"] == "2014"


def test_never_overwrites_existing_values(env):
    env["modal"] = "Boom Bap"
    env["tags"] = {"tracknumber": ["99"], "date": ["1999"], "genre": ["Pop"]}
    t = {"title": "Outro", "artist": "Freddie Gibbs", "album": TONITE,
         "track_number": 3, "disc_number": 2, "release_year": "2020",
         "album_image": "https://spotify/cover.jpg", "genre": "Gangsta Rap"}
    before = dict(t)
    dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t == before


def test_unknown_genre_is_treated_as_missing(env):
    env["modal"] = "Boom Bap"
    t = dict(_thin(), genre="Unknown")
    dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert t["genre"] == "Boom Bap"


def test_nothing_found_leaves_safe_defaults(env):
    env["meta"] = {}
    t = _thin(title="Nowhere")
    dl._fill_missing_meta(t, pathlib.Path("x.mp3"))
    assert "track_number" not in t and t["genre"] == "Unknown"
    assert " - 01 Nowhere" in dl._track_filename(t)   # _tag_file/naming default


def test_deezer_album_meta_picks_exact_album_and_caches(monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        if "/search/album" in url:
            return {"data": [
                {"id": 1, "title": TONITE + " (Deluxe)", "artist": {"name": "Freddie Gibbs"}},
                {"id": 2, "title": "The Tonite Show with Freddie Gibbs & The Worlds Freshest",
                 "artist": {"name": "Freddie Gibbs"}},
                {"id": 3, "title": TONITE, "artist": {"name": "Trae Tha Truth"}}]}
        if url.endswith("/tracks?limit=300"):
            return {"data": [{"title": "Outro", "track_position": 10, "disk_number": 1}]}
        return {"release_date": "2014-05-13", "cover_xl": "c.jpg",
                "genres": {"data": [{"name": "Rap/Hip Hop"}]}}

    monkeypatch.setattr(dl, "_deezer_get", fake_get)
    monkeypatch.setattr(dl, "_ALBUM_META", {})
    m = dl._deezer_album_meta("Freddie Gibbs", TONITE)
    assert any("/album/2" in c for c in calls)          # exact name (& == and), right artist
    assert m == {"year": "2014", "cover": "c.jpg", "genre": "Rap/Hip Hop",
                 "tracks": [("Outro", 1, 1)]}   # album-wide position (2026-10-17)
    n = len(calls)
    dl._deezer_album_meta("Freddie Gibbs", TONITE)
    assert len(calls) == n                               # cached
