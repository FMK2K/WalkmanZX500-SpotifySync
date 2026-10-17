"""
walkman_genre_backfill.py — Task 47.5: give every device file whose genre
tag is blank or "Unknown" a real genre, in the library's own vocabulary.

The Sony player's Genre browse view lumps those files under "Unknown".
Same pull / retag / safe-overwrite-push pattern as walkman_year_backfill.py
(same path -> is_favorites / playlist rows untouched). Resumable: header
reads and writes are recorded in state/genre_backfill_state.json.

Genre, first hit wins:
  1. album     — the genre most of the same folder's other files carry
  2. cache     — genre_client's per-track cache ("artist|title")
  3. library   — genre_graph artist_modal (the library's genre for the artist)
  4. device    — the genre most of this artist's other device files carry
  5. graph     — genre_graph.infer_genre_for_artist (collaborator vote)
  6. deezer    — Deezer album genre, mapped via genre_client._normalize_genre
Nothing found -> left alone (still "Unknown").

Usage:
    python walkman_genre_backfill.py --dry-run
    python walkman_genre_backfill.py
    python walkman_genre_backfill.py --limit 200
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import config
import adb_transfer as adb
import walkman_dedup as wd

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = config.BASE_DIR
STATE = ROOT / "genre_backfill_state.json"
_HDR = 300_000
_UNKNOWN = {"", "unknown", "other", "none", "genre"}


def _is_unknown(g: str) -> bool:
    return (g or "").strip().lower() in _UNKNOWN


def _read_tags(local: Path) -> list:
    """[artist, album, title, genre] from the file's tags ('' when absent)."""
    try:
        from mutagen import File as MF
        a = MF(local, easy=True)
        t = (a.tags if a is not None else None) or {}
        get = lambda k: str((t.get(k) or [""])[0]).strip()
        return [get("albumartist") or get("artist"), get("album"), get("title"), get("genre")]
    except Exception:
        return ["", "", "", ""]


def _write_genre(path: Path, genre: str) -> bool:
    try:
        if path.suffix.lower() == ".mp3":
            from mutagen.id3 import ID3, TCON
            from mutagen.mp3 import MP3
            from id3_helpers import save_v23_id3
            try:
                id3 = ID3(path)
            except Exception:
                MP3(path).add_tags(); id3 = ID3(path)
            id3.delall("TCON")
            id3.add(TCON(encoding=3, text=[genre]))
            save_v23_id3(id3)
        else:
            from mutagen.flac import FLAC
            a = FLAC(path)
            a["genre"] = genre
            a.save()
        return True
    except Exception as e:
        print(f"    ! genre write failed ({path.name}): {e}")
        return False


def _majority(c: Counter) -> str:
    return c.most_common(1)[0][0] if c else ""


def resolve_genres(tags: dict, unknown: list) -> dict:
    """tags: key -> [artist, album, title, genre] for every scanned file;
    unknown: keys to resolve. Returns key -> (genre, source)."""
    import genre_client as gc
    import genre_graph as gg
    import downloader as dl
    try:
        graph = gg.load_graph()
    except Exception:
        graph = None
    try:
        cache = gc._get_genre_cache()
    except Exception:
        cache = {}

    by_folder, by_artist = defaultdict(Counter), defaultdict(Counter)
    for key, (artist, _al, _t, genre) in tags.items():
        if not _is_unknown(genre):
            by_folder[(key[0], key[1])][genre] += 1
            by_artist[gg._norm_artist(artist)][genre] += 1

    out = {}
    for key in unknown:
        artist, album, title, _g = tags[key]
        na = gg._norm_artist(artist)
        hit = (cache.get(gc._cache_key(artist, title)) or {}) if artist and title else {}
        for src, g in (
            ("album",   lambda: _majority(by_folder[(key[0], key[1])])),
            ("cache",   lambda: hit.get("genre", "") if isinstance(hit, dict) else ""),
            # artist-based sources need an artist -- a blank one (unreadable
            # header) would pool every other blank-artist file into one vote
            ("library", lambda: graph.artist_modal.get(na, "") if graph and na else ""),
            ("device",  lambda: _majority(by_artist[na]) if na else ""),
            ("graph",   lambda: (gg.infer_genre_for_artist(graph, artist) or "") if graph and na else ""),
            ("deezer",  lambda: gc._normalize_genre(dl._deezer_album_meta(artist, album).get("genre", ""))
                                 if artist and album else ""),
        ):
            g = g()
            if not _is_unknown(g):
                out[key] = (g, src)
                break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="write at most N files")
    args = ap.parse_args()

    st = {"tags": {}, "done": []}
    if STATE.exists():
        try:
            st = json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:
            pass
    tags = {tuple(k.split("\t")): v for k, v in st.get("tags", {}).items()}
    done = set(tuple(x) for x in st.get("done", []))

    def _save():
        STATE.write_text(json.dumps({"tags": {"\t".join(k): v for k, v in tags.items()},
                                     "done": [list(x) for x in done]}, ensure_ascii=False),
                         encoding="utf-8")

    files, _ = wd._bulk_device_scan(wd._default_storages())
    audio = [f for f in files if f["filename"].lower().endswith((".mp3", ".flac"))
             and ".deleted" not in f["parts"]]
    by_key = {(f["storage"], "/".join(f["parts"]), f["filename"]): f for f in audio}
    tags = {k: v for k, v in tags.items() if k in by_key}     # drop files no longer there
    todo = [k for k in by_key if k not in tags]
    print(f"scanned {len(audio)} file(s); {len(tags)} header(s) cached, {len(todo)} to read")

    for i, key in enumerate(todo, 1):
        f = by_key[key]
        tmp = Path(tempfile.mkdtemp())
        hp = tmp / f["filename"]
        try:
            ok = adb.read_file_header_from_device(
                src_parts=f["parts"], filename=f["filename"], dest_local=hp,
                device_name=config.DEVICE_NAME, storage_name=f["storage"], max_bytes=_HDR)
            if ok and hp.exists():
                tags[key] = _read_tags(hp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if i % 200 == 0:
            print(f"  read {i}/{len(todo)} ..."); _save()
    _save()

    unknown = [k for k, v in tags.items() if _is_unknown(v[3]) and k not in done]
    print(f"\nunknown-genre files: {len(unknown)} of {len(tags)}")
    plan = resolve_genres(tags, unknown)
    src_counts = Counter(s for _g, s in plan.values())
    print(f"resolvable: {len(plan)}  by source: {dict(src_counts)}  "
          f"(unresolved, left as-is: {len(unknown) - len(plan)})")

    if args.dry_run:
        for k, (g, s) in list(plan.items())[:40]:
            print(f"  {g:<20} [{s:<7}] {k[1]}/{k[2]}")
        if len(plan) > 40:
            print(f"  ... and {len(plan) - 40} more")
        print("\nDRY-RUN — pass no --dry-run to write")
        return 0

    n_write = n_fail = n_skip = 0
    for key, (genre, _src) in plan.items():
        if args.limit and n_write >= args.limit:
            break
        f = by_key[key]
        tmp = Path(tempfile.mkdtemp())
        lp = tmp / f["filename"]
        push_failed = False
        try:
            ok = adb.read_file_from_device(
                src_parts=f["parts"], filename=f["filename"], dest_local=lp,
                device_name=config.DEVICE_NAME, storage_name=f["storage"])
            if not (ok and lp.exists()):
                n_fail += 1
                continue
            real = _read_tags(lp)[3]
            if not _is_unknown(real):       # header read was cut short (big FLAC art)
                tags[key][3] = real
                n_skip += 1
                continue
            if not _write_genre(lp, genre):
                n_fail += 1
                continue
            if adb.copy_file_to_device(src=lp, dest_parts=f["parts"], device_name=config.DEVICE_NAME,
                                       storage_name=f["storage"], overwrite=True):
                n_write += 1
                done.add(key)
                tags[key][3] = genre
            else:
                n_fail += 1
                push_failed = True
        except Exception as e:
            print(f"    ! {f['filename']}: {e}"); n_fail += 1
            push_failed = True
        finally:
            # a failed overwrite push can leave the device file gone (see
            # walkman_year_backfill.py) -- keep the valid retagged copy
            if push_failed and lp.exists():
                try:
                    rec = ROOT / ".genre_backfill_recovery"
                    rec.mkdir(exist_ok=True)
                    shutil.copy2(lp, rec / f["filename"])
                    print(f"    !! PUSH FAILED — stashed valid copy to {rec / f['filename']}")
                except Exception as _re:
                    print(f"    !! recovery stash failed: {_re}")
            shutil.rmtree(tmp, ignore_errors=True)
        if n_write and n_write % 25 == 0:
            _save()
    _save()

    print(f"\ngenre written={n_write}  failed={n_fail}  already-had-genre={n_skip}  "
          f"unresolved={len(unknown) - len(plan)}")
    print("Trigger a device 'Update database' rescan to refresh the Genre view.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
