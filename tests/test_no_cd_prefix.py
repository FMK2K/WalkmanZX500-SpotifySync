"""2026-10-17: multi-disc downloads were named 'Artist - Album - CD2 - 02 Title',
which normalize could not parse (title kept 'CD2 - 02 ...' -> never matched,
never renumbered). Names are now 'Artist - Album - NN Title' with album-wide
numbers, and legacy CD-prefixed names parse."""
import downloader
import path_utils
import walkman_album_normalize as n
import walkman_deluxe_merge as dm

T = {"artist": "Don Toliver", "album_artist": "Don Toliver", "album": "HARDSTONE PSYCHO",
     "title": "GLOCK", "track_number": "6", "disc_number": "2", "artists": ["Don Toliver"]}


def test_downloader_name_has_no_cd_prefix():
    assert downloader._track_filename(dict(T)) == "Don Toliver - HARDSTONE PSYCHO - 06 GLOCK"


def test_path_utils_name_has_no_cd_prefix():
    assert "CD2" not in path_utils.canonical_filename(dict(T), ".mp3")


def test_legacy_cd_name_parses_to_bare_title():
    fn = "Don Toliver - HARDSTONE PSYCHO - CD2 - 02 GLOCK.mp3"
    assert dm._split_name(fn) == ("Don Toliver", "HARDSTONE PSYCHO", "GLOCK")
    assert n._file_num(fn) == ""          # per-disc number: always renumber
    assert n._file_num("Don Toliver - HARDSTONE PSYCHO - 06 GLOCK.mp3") == "06"


def test_deezer_meta_positions_are_album_wide(monkeypatch):
    data = {"/search/album": {"data": [{"id": 1}]},
            "/album/1/tracks": {"data": [{"title": "A", "track_position": 1, "disk_number": 1},
                                         {"title": "B", "track_position": 1, "disk_number": 2}]},
            "/album/1": {}}
    def fake(url, *a, **k):
        path = url.split("api.deezer.com")[-1].split("?")[0]
        return data.get(path, {})
    monkeypatch.setattr(downloader, "_deezer_get", fake)
    downloader._ALBUM_META.clear()
    meta = downloader._deezer_album_meta("X", "Y")
    assert meta["tracks"] == [("A", 1, 1), ("B", 2, 2)]
