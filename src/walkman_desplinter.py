"""
walkman_desplinter.py — collapse split album folders into one canonical
Music/<AlbumArtist>/<Album>/ folder.

Why: after audit run #4 (2026-09-05) the SD card had ~2,616 album names
living as BOTH Music/<Album>/ AND Music/<Artist>/<Album>/, plus ~1,668
folders orphaned under a buggy Music/Music/. artist-completeness /
catalog-fill can't match a half-here / half-there album, so the fill
step re-downloads tracks that are already present and manufactures more
duplicates.

This is a narrow, predictable alternative to re-running the whole audit
(whose _consolidate_duplicate_folders groups by folder-NAME — so two
different albums that share a title get merged — and whose _cleanup pass
makes a DeepSeek call per folder).

How:
  - one bulk `adb ls -lR` scan of the library
  - group files by (norm_artist, norm_album) taken from the FILENAME
    ("Artist - Album - NN Title.ext"), never the folder name
  - for every group whose files span more than one folder, move each file
    to the canonical folder with `adb mv` (instant, same filesystem)
  - favorited / playlisted files ARE moved too (2026-09-07): a move is
    non-destructive, the Sony is_favorites row re-matches by content on the
    next DB rescan, and favsync regenerates the M3U8s afterward. (Was PINned
    before — that left albums permanently folder-split.)
  - if the destination filename already exists, the file is left in place
    and logged as a duplicate for the dedup pass to resolve — never
    overwritten. 2026-10-17: dedup never resolved these (597 pairs, all
    same-size, 482 with a fav/pl copy -> PROTECTED), so they stalled the audit
    loop. Now: same size AND same on-device md5 -> soft-delete one copy to
    Music/.deleted/ (the fav/pl copy is the one kept, moved into place).
    Same name, DIFFERENT size (same name == same format): the fav/pl copy
    wins, else the larger file; the other is soft-deleted. Unknown size ->
    left in place as before.
  - cross-storage members (SD vs internal) are left alone
  - after a real run, now-empty source folders are rmdir'd

Usage:
    python walkman_desplinter.py                # dry-run report
    python walkman_desplinter.py --execute
    python walkman_desplinter.py --execute --no-rmdir
"""
from __future__ import annotations

import os
import sys
import re
import collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import adb_transfer as adb
import walkman_dedup as wd

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

MUSIC_ROOT = getattr(config, "MUSIC_ROOT", "Music")
_BAD = set('<>:"/\\|?*')


def _sanitize(s: str) -> str:
    return "".join(c for c in (s or "") if c not in _BAD).strip().rstrip(".")


def _split_name(filename: str):
    """('Artist - Album - NN Title.ext') -> (artist, album) or (None, None)."""
    stem = os.path.splitext(filename)[0]
    bits = [b.strip() for b in stem.split(" - ")]
    if len(bits) < 3:
        return None, None
    artist, album = bits[0], bits[1]
    if not artist or not album:
        return None, None
    return artist, album


def _is_nested_music(parts: list) -> bool:
    return len(parts) >= 2 and parts[0].lower() == MUSIC_ROOT.lower() and parts[1].lower() == MUSIC_ROOT.lower()


def _human(storage: str, parts: list, filename: str) -> str:
    return f"{storage}/" + "/".join(list(parts) + [filename])


def main() -> int:
    execute = "--execute" in sys.argv
    do_rmdir = "--no-rmdir" not in sys.argv

    protected = set()
    try:
        protected = wd._load_favplaylist_protected_paths()
    except Exception as e:
        print(f"[warn] could not load favorites/playlists protection: {e}")
    print(f"protected favorited/playlisted paths: {len(protected)}")

    files, _sizes = wd._bulk_device_scan(wd._default_storages())
    print(f"scanned {len(files)} audio file(s)")
    if not files:
        print("no files — aborting")
        return 1

    at = {(f["storage"], tuple(f["parts"]), f["filename"]): f for f in files}

    # group by (norm_artist, norm_album)
    groups: dict = collections.defaultdict(list)
    raw_names: dict = collections.defaultdict(collections.Counter)
    for f in files:
        artist, album = _split_name(f["filename"])
        if artist is None:
            continue
        key = (wd._norm(artist), wd._norm(album))
        if not key[0] or not key[1]:
            continue
        groups[key].append(f)
        raw_names[key][(artist, album)] += 1

    n_move = n_pin = n_collision = n_crossstorage = 0
    moves: list = []          # (src_f, canon_storage, canon_parts, src_path, dest_path, hs, hd)
    dups: list = []           # (src_f, canon_storage, canon_parts, src_path, dest_path, hs, hd)
    touched_src_folders: set = set()

    split_groups = 0
    for key, gfiles in groups.items():
        folders = {(f["storage"], tuple(f["parts"])) for f in gfiles}
        if len(folders) <= 1:
            continue
        split_groups += 1

        # storage with the most files in this group wins
        by_storage = collections.Counter(f["storage"] for f in gfiles)
        canon_storage = by_storage.most_common(1)[0][0]

        # canonical parts: prefer an existing 3-part Music/<A>/<B> folder on the
        # canon storage whose artist normalises to ours and isn't nested-Music;
        # otherwise construct one from the most common raw (artist, album).
        canon_parts = None
        cand_folders = sorted(
            (fp for (st, fp) in folders
             if st == canon_storage and len(fp) == 3
             and fp[0].lower() == MUSIC_ROOT.lower()
             and not _is_nested_music(list(fp))
             and wd._norm(fp[1]) == key[0]),
            key=lambda fp: -sum(1 for f in gfiles if f["storage"] == canon_storage and tuple(f["parts"]) == fp),
        )
        if cand_folders:
            canon_parts = list(cand_folders[0])
        else:
            (r_artist, r_album), _ = raw_names[key].most_common(1)[0]
            canon_parts = [MUSIC_ROOT, _sanitize(r_artist), _sanitize(r_album)]

        if _is_nested_music(canon_parts) or len(canon_parts) != 3 or not canon_parts[1] or not canon_parts[2]:
            continue

        canon_root = adb._get_storage_path(canon_storage)
        canon_dir = canon_root + "/" + "/".join(canon_parts)

        for f in gfiles:
            st, parts, fn = f["storage"], list(f["parts"]), f["filename"]
            if st != canon_storage:
                n_crossstorage += 1
                continue
            if tuple(parts) == tuple(canon_parts):
                continue  # already canonical
            hp = _human(st, parts, fn)
            # 2026-09-07 — a favorited/playlisted file IS moved now (was PINned,
            # which left albums folder-split whenever an old favorited copy sat
            # in a different folder than the rest). desplinter only MOVES (never
            # deletes), a move keeps the content-matched favorite, and favsync
            # rebuilds the M3U8s right after. Same change as walkman_deluxe_merge.
            if hp.replace("\\", "/").strip() in protected:
                n_pin += 1
                print(f"  MOVE (fav/pl) {hp}")
            src_root = adb._get_storage_path(st)
            src_path = src_root + "/" + "/".join(parts + [fn])
            dest_path = canon_dir + "/" + fn
            if (canon_storage, tuple(canon_parts), fn) in at:
                # sizes live in the scan's 2nd return value, not on the file dicts
                s_src = _sizes.get((st, tuple(parts), fn))
                s_dst = _sizes.get((canon_storage, tuple(canon_parts), fn))
                if s_src and s_src == s_dst:
                    dups.append((f, canon_storage, canon_parts, src_path, dest_path,
                                 hp, _human(canon_storage, canon_parts, fn)))
                    touched_src_folders.add((st, tuple(parts)))
                    continue
            moves.append((f, canon_storage, canon_parts, src_path, dest_path,
                          hp, _human(canon_storage, canon_parts, fn)))
            touched_src_folders.add((st, tuple(parts)))

    print(f"\nsplit album groups: {split_groups}")
    print(f"planned moves: {len(moves)}   pinned: {n_pin}   cross-storage skipped: {n_crossstorage}")
    print(f"same-name same-size duplicates: {len(dups)}")

    # device path (lowercased: storage is case-insensitive, 2026-10-17 audit left
    # 28 "Solo Steppin"/"SOLO STEPPIN" pairs as unknown-size) -> (size, fav/pl
    # protected); follows files as they move
    roots = {st: adb._get_storage_path(st) for st in {k[0] for k in _sizes}}
    dinfo = {(roots[st] + "/" + "/".join(list(p) + [fn])).lower(): (sz, _human(st, list(p), fn) in protected)
             for (st, p, fn), sz in _sizes.items()}

    def _md5(path: str) -> str:
        out = adb._adb_cmd(["shell", "sh", "-c", "md5sum " + adb._shell_quote(path)]) or ""
        return out.split()[0] if out.split() else ""

    n_dup = n_dup_skip = 0
    for f, cst, cparts, src, dest, hs, hd in dups:
        m1, m2 = _md5(src), _md5(dest)
        if not m1 or m1 != m2:
            n_dup_skip += 1
            print(f"  DUP-SKIP (md5 {'unreadable' if not m1 else 'differs'}): {hs}")
            continue
        keep_src = hs in protected and hd not in protected
        if keep_src:
            print(f"  DUP  trash {hd}  (keep fav/pl copy {hs}, moved into place)")
        else:
            print(f"  DUP  trash {hs}  (identical copy kept at {hd})")
        if not execute:
            n_dup += 1
            continue
        if keep_src:
            ok = (wd._soft_delete(cst, list(cparts), f["filename"])
                  and adb._mv(src, dest))
        else:
            ok = wd._soft_delete(f["storage"], list(f["parts"]), f["filename"])
        n_dup += bool(ok)
        if not ok:
            print(f"  DUP-FAILED {hs}")
        elif keep_src:
            dinfo[dest.lower()] = dinfo.pop(src.lower(), (None, False))
    print(f"identical duplicates {'resolved' if execute else 'to resolve'}: {n_dup}   "
          f"skipped (md5): {n_dup_skip}")

    if not execute:
        for _f, _cs, _cp, src, dest, hs, hd in moves[:40]:
            print(f"  MOVE {hs}\n    -> {hd}")
        if len(moves) > 40:
            print(f"  ... and {len(moves) - 40} more")

    import subprocess

    def _exists(path: str) -> bool:
        try:
            return adb._exists(path)
        except Exception:
            return False

    n_coll = 0
    for i, (f, cst, cparts, src, dest, hs, hd) in enumerate(moves, 1):
        if dest.lower() in dinfo or (execute and _exists(dest)):
            s_src, p_src = dinfo.get(src.lower(), (None, False))
            s_dst, p_dst = dinfo.get(dest.lower(), (None, False))
            if not s_src or not s_dst or (s_src == s_dst and p_src == p_dst):
                n_collision += 1
                print(f"  COLLISION (left in place for dedup): {hs}")
                continue
            keep_src = p_src > p_dst or (p_src == p_dst and s_src > s_dst)
            why = "fav/pl" if p_src != p_dst else f"{max(s_src, s_dst)} B > {min(s_src, s_dst)} B"
            print(f"  COLL trash {hd if keep_src else hs}  (kept {hs if keep_src else hd}: {why})")
            if execute:
                ok = (wd._soft_delete(cst, list(cparts), f["filename"]) and adb._mv(src, dest)
                      if keep_src else wd._soft_delete(f["storage"], list(f["parts"]), f["filename"]))
                if not ok:
                    print(f"  COLL-FAILED {hs}")
                    continue
            n_coll += 1
            moved = dinfo.pop(src.lower(), (None, False))
            if keep_src:
                dinfo[dest.lower()] = moved
            continue
        if not execute:
            n_move += 1
            dinfo[dest.lower()] = dinfo.pop(src.lower(), (None, False))
            continue
        try:
            ok = adb._mv(src, dest)
        except Exception as e:
            print(f"  ERROR mv {hs}: {e}")
            continue
        if ok:
            n_move += 1
            dinfo[dest.lower()] = dinfo.pop(src.lower(), (None, False))
        else:
            print(f"  MV-FAILED {hs}")
        if i % 100 == 0:
            print(f"  ... {i}/{len(moves)}")

    print(f"collisions {'resolved' if execute else 'to resolve'} (fav/pl or larger kept): {n_coll}")
    print(f"\n{'moved' if execute else 'would move'}: {n_move}   collisions left for dedup: {n_collision}")
    if not execute:
        print("\nDRY-RUN — pass --execute to move")
        return 0

    if do_rmdir and touched_src_folders:
        n_rm = 0
        env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
        for st, parts in sorted(touched_src_folders, key=lambda x: -len(x[1])):
            if list(parts) == [MUSIC_ROOT]:
                continue
            d = adb._get_storage_path(st) + "/" + "/".join(parts)
            try:
                subprocess.run(["adb", "shell", "rmdir", d], capture_output=True, env=env, timeout=20)
                if not _exists(d):
                    n_rm += 1
            except Exception:
                pass
        print(f"removed {n_rm} now-empty source folder(s)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
