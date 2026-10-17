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


def test_main_never_overwrites_a_real_genre_hidden_by_short_header(monkeypatch, tmp_path, env):
    import shutil, subprocess, sys
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    dev = tmp_path / "device"; dev.mkdir()

    def mk(name, genre):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-t", "1", "-metadata", f"genre={genre}", "-metadata", "artist=Tems",
                        "-metadata", "album=Born in the Wild", str(dev / name)], check=True)
    mk("Tems - Born in the Wild - 03 Burning.mp3", "Unknown")      # truly unknown
    mk("Tems - Born in the Wild - 04 Wickedest.flac", "Jazz")       # header read comes back blank
    mk("Tems - Born in the Wild - 05 Ready.mp3", "Alt R&B")         # sibling -> album majority
    files = [{"storage": "SD card", "parts": ["Music", "Born in the Wild"], "filename": f.name}
             for f in sorted(dev.iterdir())]

    def header(src_parts, filename, dest_local, **k):
        if filename.endswith(".flac"):            # simulate a header cut short by big cover art
            dest_local.write_bytes(b"fLaC")
        else:
            shutil.copy2(dev / filename, dest_local)
        return True
    pushed = []
    monkeypatch.setattr(gb, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(gb.wd, "_bulk_device_scan", lambda storages: (files, {}))
    monkeypatch.setattr(gb.wd, "_default_storages", lambda: [])
    monkeypatch.setattr(gb.adb, "read_file_header_from_device", header)
    monkeypatch.setattr(gb.adb, "read_file_from_device",
                        lambda src_parts, filename, dest_local, **k: shutil.copy2(dev / filename, dest_local) or True)
    monkeypatch.setattr(gb.adb, "copy_file_to_device",
                        lambda src, dest_parts, **k: pushed.append((src.name, gb._read_tags(src)[3])) or True)
    env["modal"] = {"tems": "Afrobeats"}
    monkeypatch.setattr(sys, "argv", ["walkman_genre_backfill.py"])
    assert gb.main() == 0
    # both unknown-looking files resolve to the album's "Alt R&B"; the FLAC's
    # full file shows its real genre, so only the MP3 is written
    assert pushed == [("Tems - Born in the Wild - 03 Burning.mp3", "Alt R&B")]


def test_blank_artist_never_borrows_other_blank_files_genre(env):
    other = K("Somebody - Else", "x.flac")
    blank = K("Denzel Curry - ii", "y.flac")
    tags = {other: ["", "", "", "East Coast Rap"],      # unreadable header, real genre
            blank: ["", "", "", ""]}                     # unreadable header, other folder
    assert gb.resolve_genres(tags, [blank]) == {}


def test_launchable_from_gui_and_run_tool():
    import pathlib
    src = pathlib.Path(gb.__file__).parent
    assert '"walkman_genre_backfill.py",' in (src / "cli_runner.py").read_text(encoding="utf-8")
    gui = (src / "main.py").read_text(encoding="utf-8")
    assert '["walkman_genre_backfill.py", "--dry-run"]' in gui and '["walkman_genre_backfill.py"]' in gui
