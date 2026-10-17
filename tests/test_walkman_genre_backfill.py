"""Task 47.5 — device genre backfill: which genre an Unknown file gets."""
import types

import pytest

import downloader as dl
import genre_client as gc
import genre_graph as gg
import walkman_genre_backfill as gb


@pytest.fixture
def env(monkeypatch):
    s = {"cache": {}, "modal": {}, "infer": None, "deezer": ""}
    monkeypatch.setattr(gc, "_get_genre_cache", lambda: s["cache"])
    monkeypatch.setattr(gg, "load_graph", lambda: types.SimpleNamespace(artist_modal=s["modal"]))
    monkeypatch.setattr(gg, "infer_genre_for_artist", lambda g, a: s["infer"])
    monkeypatch.setattr(dl, "_deezer_album_meta", lambda a, al: {"genre": s["deezer"]})
    return s


def K(folder, fn):
    return ("SD card", "Music/" + folder, fn)


U = K("Tems - Born in the Wild", "Tems - Born in the Wild - 03 Burning.mp3")


def _resolve(tags):
    return gb.resolve_genres(tags, [U])


def test_album_siblings_win(env):
    env["modal"] = {"tems": "Afrobeats"}
    tags = {U: ["Tems", "Born in the Wild", "Burning", "Unknown"],
            K("Tems - Born in the Wild", "a.mp3"): ["Tems", "Born in the Wild", "Wickedest", "Alt R&B"],
            K("Tems - Born in the Wild", "b.mp3"): ["Tems", "Born in the Wild", "Ready", "Alt R&B"]}
    assert _resolve(tags)[U] == ("Alt R&B", "album")


def test_cache_then_library_then_device(env):
    tags = {U: ["Tems", "Born in the Wild", "Burning", ""],
            K("Tems - Other", "x.mp3"): ["Tems", "Other", "X", "Neo Soul"]}
    env["cache"] = {gc._cache_key("Tems", "Burning"): {"genre": "Afrobeats"}}
    env["modal"] = {"tems": "Alt R&B"}
    assert _resolve(tags)[U] == ("Afrobeats", "cache")
    env["cache"] = {gc._cache_key("Tems", "Burning"): {"genre": ""}}   # blank cache entry
    assert _resolve(tags)[U] == ("Alt R&B", "library")
    env["modal"] = {}
    assert _resolve(tags)[U] == ("Neo Soul", "device")


def test_graph_then_deezer_normalized(env):
    tags = {U: ["Tems", "Born in the Wild", "Burning", "unknown"]}
    env["infer"] = "Afrobeats"
    assert _resolve(tags)[U] == ("Afrobeats", "graph")
    env["infer"] = None
    env["deezer"] = "Rap/Hip Hop"
    assert _resolve(tags)[U] == ("Hip-Hop", "deezer")    # mapped to library vocabulary


def test_nothing_found_leaves_file_alone(env):
    assert _resolve({U: ["Tems", "Born in the Wild", "Burning", ""]}) == {}


@pytest.mark.parametrize("g,unknown", [("", True), ("Unknown", True), (" unknown ", True),
                                        ("Other", True), ("Afrobeats", False), ("Hip-Hop", False)])
def test_is_unknown(g, unknown):
    assert gb._is_unknown(g) is unknown


@pytest.mark.parametrize("ext", [".mp3", ".flac"])
def test_write_genre_mp3_and_flac(tmp_path, ext):
    import shutil, subprocess
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    p = tmp_path / ("x" + ext)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-t", "1", "-metadata", "genre=Unknown", "-metadata", "title=Burning", str(p)], check=True)
    assert gb._read_tags(p)[2:] == ["Burning", "Unknown"]
    assert gb._write_genre(p, "Afrobeats")
    assert gb._read_tags(p)[2:] == ["Burning", "Afrobeats"]      # title untouched
