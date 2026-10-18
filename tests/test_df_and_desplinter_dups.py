"""2026-10-17: (1) the ZX500's toybox df rejects -B1, so the balanced router
read -1 for both storages and ran in DEGRADED MODE; (2) desplinter left
same-name copies "for dedup", which never resolved them, stalling the audit."""
import sys
import adb_transfer as adb
import walkman_dedup as wd
import walkman_desplinter as ds

DF_K = ("Filesystem              1K-blocks      Used Available Use% Mounted on\n"
        "/mnt/media_rw/4A21-0000 244465664 151287552  93178112  62% /storage/4A21-0000\n")


def test_df_uses_k_and_returns_bytes(monkeypatch):
    calls = []

    def fake(args, **kw):
        calls.append(args)
        return "" if "-B1" in args else DF_K
    monkeypatch.setattr(adb, "_adb_cmd", fake)
    monkeypatch.setattr(adb, "_get_storage_path", lambda s: "/storage/4A21-0000")
    assert adb.get_device_free_space("", "SD card") == 93178112 * 1024
    assert adb.get_device_storage_pct_used("SD card") == 62.0
    assert all("-B1" not in c for c in calls)


def _f(parts, fn, size):
    return {"storage": "SD card", "parts": parts, "filename": fn, "size": size}


def _run(monkeypatch, files, protected, md5s, execute=True, on_device=True):
    trashed, moved = [], []
    sizes = {(f["storage"], tuple(f["parts"]), f["filename"]): f.pop("size") for f in files}
    monkeypatch.setattr(wd, "_bulk_device_scan", lambda st: (files, sizes))
    monkeypatch.setattr(wd, "_default_storages", lambda: [])
    monkeypatch.setattr(wd, "_load_favplaylist_protected_paths", lambda: set(protected))
    monkeypatch.setattr(wd, "_soft_delete", lambda st, parts, fn, **kw: trashed.append((tuple(parts), fn)) or True)
    monkeypatch.setattr(adb, "_get_storage_path", lambda s: "/sd")
    monkeypatch.setattr(adb, "_exists", lambda p: on_device)
    monkeypatch.setattr(adb, "_mv", lambda a, b: moved.append((a, b)) or True)
    monkeypatch.setattr(adb, "_adb_cmd", lambda args, **kw:
                        f"{md5s.get(args[-1].split('md5sum ')[-1].strip(chr(39)), '')}  x")
    monkeypatch.setattr(sys, "argv", ["x", "--execute", "--no-rmdir"] if execute else ["x"])
    ds.main()
    return trashed, moved


FN = "Tyler - Goblin - 01 Yonkers.mp3"
CANON = ["Music", "Tyler", "Goblin"]
SPLIT = ["Music", "Goblin"]


def test_identical_copy_trashes_the_split_copy(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 100), _f(CANON, "Tyler - Goblin - 02 Sandwitches.mp3", 5)]
    md5s = {f"/sd/Music/Goblin/{FN}": "aa", f"/sd/Music/Tyler/Goblin/{FN}": "aa"}
    trashed, moved = _run(monkeypatch, files, [], md5s)
    assert trashed == [(tuple(SPLIT), FN)] and moved == []


def test_fav_copy_is_kept_and_moved_into_place(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 100), _f(CANON, "Tyler - Goblin - 02 Sandwitches.mp3", 5)]
    md5s = {f"/sd/Music/Goblin/{FN}": "aa", f"/sd/Music/Tyler/Goblin/{FN}": "aa"}
    trashed, moved = _run(monkeypatch, files, [f"SD card/Music/Goblin/{FN}"], md5s)
    assert trashed == [(tuple(CANON), FN)]
    assert moved == [(f"/sd/Music/Goblin/{FN}", f"/sd/Music/Tyler/Goblin/{FN}")]


def test_md5_mismatch_touches_nothing(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 100), _f(CANON, "Tyler - Goblin - 02 Sandwitches.mp3", 5)]
    md5s = {f"/sd/Music/Goblin/{FN}": "aa", f"/sd/Music/Tyler/Goblin/{FN}": "bb"}
    assert _run(monkeypatch, files, [], md5s) == ([], [])


S2 = "Tyler - Goblin - 02 Sandwitches.mp3"


def test_collision_smaller_split_copy_is_trashed(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 99), _f(CANON, S2, 5)]
    assert _run(monkeypatch, files, [], {}) == ([(tuple(SPLIT), FN)], [])


def test_collision_larger_split_copy_replaces_canon(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 150), _f(CANON, S2, 5)]
    assert _run(monkeypatch, files, [], {}) == (
        [(tuple(CANON), FN)], [(f"/sd/Music/Goblin/{FN}", f"/sd/Music/Tyler/Goblin/{FN}")])


def test_collision_fav_copy_wins_even_if_smaller(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 50), _f(CANON, S2, 5)]
    trashed, moved = _run(monkeypatch, files, [f"SD card/Music/Goblin/{FN}"], {})
    assert trashed == [(tuple(CANON), FN)]
    assert moved == [(f"/sd/Music/Goblin/{FN}", f"/sd/Music/Tyler/Goblin/{FN}")]


def test_two_split_copies_collide_mid_run(monkeypatch):
    # canon folder lacks the file; both split copies head there: one moves, the larger is kept
    other = ["Music", "Music", "Goblin"]
    files = [_f(CANON, S2, 5), _f(CANON, "Tyler - Goblin - 03 Radicals.mp3", 5),
             _f(SPLIT, FN, 80), _f(other, FN, 120)]
    trashed, moved = _run(monkeypatch, files, [], {}, on_device=False)
    dest = f"/sd/Music/Tyler/Goblin/{FN}"
    assert all(m[1] == dest for m in moved)
    # whichever order: the 80-byte copy ends up trashed, the 120-byte copy ends up at dest
    assert moved[-1][0] == f"/sd/Music/Music/Goblin/{FN}"
    assert trashed in ([(tuple(SPLIT), FN)], [(tuple(CANON), FN)])


def test_unknown_size_collision_touches_nothing(monkeypatch):
    files = [_f(CANON, FN, None), _f(SPLIT, FN, 99), _f(CANON, S2, 5)]
    assert _run(monkeypatch, files, [], {}) == ([], [])


def test_dry_run_changes_nothing(monkeypatch):
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 100), _f(CANON, "Tyler - Goblin - 02 Sandwitches.mp3", 5)]
    md5s = {f"/sd/Music/Goblin/{FN}": "aa", f"/sd/Music/Tyler/Goblin/{FN}": "aa"}
    assert _run(monkeypatch, files, [], md5s, execute=False) == ([], [])
    files = [_f(CANON, FN, 100), _f(SPLIT, FN, 150), _f(CANON, S2, 5)]
    assert _run(monkeypatch, files, [], {}, execute=False) == ([], [])


def test_case_only_collision_uses_known_sizes(monkeypatch):
    # device storage is case-insensitive: "SOLO STEPPIN" lands on "Solo Steppin"
    lo, up = "Tyler - Goblin - 01 Solo Steppin.flac", "Tyler - Goblin - 01 SOLO STEPPIN.flac"
    files = [_f(CANON, lo, 100), _f(SPLIT, up, 150), _f(CANON, S2, 5)]
    trashed, moved = _run(monkeypatch, files, [], {})
    assert trashed == [(tuple(CANON), up)]
    assert moved == [(f"/sd/Music/Goblin/{up}", f"/sd/Music/Tyler/Goblin/{up}")]
