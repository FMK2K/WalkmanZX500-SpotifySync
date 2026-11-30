"""
walkman_tag_scan.py

Pulls the first 512 KB of every audio file from the Walkman via ADB
and reads the actual embedded tags with mutagen — reflecting exactly
what the ZX500 HiRes player sees (not Android MediaStore, which the
player ignores entirely).

ZX500 HiRes player facts (from readme_SDD.pdf):
  - Reads tags directly via its own SQLite DB (PlayerMediaProvider); MediaStore unused
  - MP3s MUST be ID3v2.3 — ID3v2.4 frames appear BLANK in the player browser
  - APIC must be baseline JPEG ≤500px ≤90KB; PNG is rejected by firmware
  - Genre from TCON; year from TYER (v2.3) or TDRC (v2.4, ignored by player)

Prerequisites:
  - Walkman connected via USB with USB Debugging on
  - walkman_snapshot.json present  (run walkman_tree_gen.py first)
  - pip install mutagen

Run:   python walkman_tag_scan.py
Out:   walkman_tag_snapshot.json  (keyed by device path)
Then:  python snapshot_cross_check.py
"""
import json, struct, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import config
import library_index
import sync_state
from adb_transfer import _ADB_EXE

try:
    import mutagen
    import mutagen.id3
    import mutagen.flac
    import mutagen.mp4
except ImportError:
    sys.exit("mutagen not installed — run: pip install mutagen")

# 2026-11-29: was Path(__file__).parent, i.e. src/ since the 2026-09-08 reorg, where
# neither file exists, so every run since then exited "snapshot not found".
SNAPSHOT = config.STATE_DIR / "walkman_snapshot.json"
OUT      = config.STATE_DIR / "walkman_tag_snapshot.json"
DB       = None   # sync_state default DB; tests point this elsewhere

PULL_KB     = 512   # covers all text frames + ≤90 KB APIC per cover_art.py limits
MAX_WORKERS = 3     # parallel ADB exec-out streams (USB bandwidth is shared)


# ---------------------------------------------------------------------------
# ADB
# ---------------------------------------------------------------------------

def adb_pull_head(device_path: str, dest: Path) -> bool:
    """Write first PULL_KB KB from device_path to dest via ADB exec-out."""
    blocks = (PULL_KB * 1024) // 512
    safe   = device_path.replace("'", r"'\''")   # POSIX shell escape
    r = subprocess.run(
        [_ADB_EXE, "exec-out", f"dd if='{safe}' bs=512 count={blocks} 2>/dev/null"],
        capture_output=True, timeout=60,
    )
    if r.returncode == 0 and r.stdout:
        dest.write_bytes(r.stdout)
        return True
    return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_progressive_jpeg(data: bytes) -> bool:
    """True if data begins with a JPEG that contains a SOF2 (progressive) marker."""
    i = 2  # skip SOI 0xFF 0xD8
    while i + 3 < len(data):
        if data[i] != 0xFF:
            break
        marker = data[i + 1]
        if marker == 0xC2:   # SOF2 = progressive DCT
            return True
        if marker == 0xC0:   # SOF0 = baseline DCT
            return False
        if marker in (0xD8, 0xD9):
            break
        seg_len = struct.unpack(">H", data[i + 2: i + 4])[0] if i + 4 <= len(data) else 0
        i += 2 + seg_len
    return False


def _apic_issues(mime: str | None, data: bytes, size_kb: float) -> list[str]:
    issues = []
    if mime == "image/png":
        issues.append(
            f"cover is PNG ({size_kb:.0f} KB) — ZX500 firmware rejects PNG; must be baseline JPEG"
        )
    elif mime == "image/jpeg":
        if _is_progressive_jpeg(data[:2048]):
            issues.append("cover is progressive JPEG — ZX500 requires baseline JPEG; art may not render")
        if size_kb > 90:
            issues.append(f"cover is {size_kb:.0f} KB — ZX500 safe limit is 90 KB (may cause slowdown)")
    return issues


# ---------------------------------------------------------------------------
# Format-specific parsers
# ---------------------------------------------------------------------------

def _parse_mp3(path: str) -> dict:
    r: dict = {
        "id3_version": None, "has_apic": False,
        "apic_mime": None, "apic_size_kb": None, "apic_progressive": None,
        "issues": [],
    }
    try:
        tags = mutagen.id3.ID3(path)
        _, minor, _ = tags.version
        r["id3_version"] = f"2.{minor}"

        if minor == 4:
            r["issues"].append(
                "ID3v2.4 — ZX500 HiRes player ignores v2.4 frames entirely; "
                "title, artist, genre, and year will appear BLANK in the player"
            )
        elif minor not in (2, 3):
            r["issues"].append(f"unusual ID3 version 2.{minor}")

        def _txt(fid: str) -> str | None:
            f = tags.get(fid)
            return str(f.text[0]).strip() if f and getattr(f, "text", None) else None

        r["tag_title"]        = _txt("TIT2")
        r["tag_artist"]       = _txt("TPE1")
        r["tag_album"]        = _txt("TALB")
        r["tag_album_artist"] = _txt("TPE2")
        r["tag_year"]         = _txt("TDRC") or _txt("TYER")
        r["tag_genre"]        = _txt("TCON")   # raw TCON value, may include legacy codes like "(18)"
        r["tag_track"]        = _txt("TRCK")
        r["tag_disc"]         = _txt("TPOS")

        apic_keys = [k for k in tags if k.startswith("APIC")]
        r["has_apic"] = bool(apic_keys)
        if apic_keys:
            apic            = tags[apic_keys[0]]
            data            = getattr(apic, "data", b"") or b""
            r["apic_mime"]     = getattr(apic, "mime", None)
            r["apic_size_kb"]  = round(len(data) / 1024, 1)
            r["apic_progressive"] = _is_progressive_jpeg(data[:2048]) if r["apic_mime"] == "image/jpeg" else None
            r["issues"].extend(_apic_issues(r["apic_mime"], data, r["apic_size_kb"]))

    except mutagen.id3.ID3NoHeaderError:
        r["issues"].append("no ID3 header found — file has no tags at all")
    except Exception as e:
        r["issues"].append(f"ID3 parse error: {e}")
    return r


def _parse_flac(path: str) -> dict:
    r: dict = {
        "id3_version": "FLAC/VorbisComment", "has_apic": False,
        "apic_mime": None, "apic_size_kb": None, "apic_progressive": None,
        "issues": [],
    }
    try:
        audio = mutagen.flac.FLAC(path)

        def _vc(key: str) -> str | None:
            t = audio.tags
            if not t:
                return None
            v = t.get(key) or t.get(key.upper()) or t.get(key.lower()) or []
            return v[0].strip() if v else None

        r["tag_title"]        = _vc("title")
        r["tag_artist"]       = _vc("artist")
        r["tag_album"]        = _vc("album")
        r["tag_album_artist"] = _vc("albumartist")
        r["tag_year"]         = _vc("date")
        r["tag_genre"]        = _vc("genre")
        r["tag_track"]        = _vc("tracknumber")
        r["tag_disc"]         = _vc("discnumber")

        pics = audio.pictures
        r["has_apic"] = bool(pics)
        if pics:
            pic              = pics[0]
            data             = pic.data or b""
            r["apic_mime"]    = pic.mime
            r["apic_size_kb"] = round(len(data) / 1024, 1)
            r["apic_progressive"] = _is_progressive_jpeg(data[:2048]) if pic.mime == "image/jpeg" else None
            r["issues"].extend(_apic_issues(pic.mime, data, r["apic_size_kb"]))

    except Exception as e:
        r["issues"].append(f"FLAC parse error: {e}")
    return r


def _parse_m4a(path: str) -> dict:
    r: dict = {
        "id3_version": "MP4/iTunes", "has_apic": False,
        "apic_mime": None, "apic_size_kb": None, "apic_progressive": None,
        "issues": [],
    }
    try:
        audio = mutagen.mp4.MP4(path)
        t = audio.tags or {}

        def _atom(key: str) -> str | None:
            v = t.get(key)
            return str(v[0]).strip() if v else None

        r["tag_title"]        = _atom("\xa9nam")
        r["tag_artist"]       = _atom("\xa9ART")
        r["tag_album"]        = _atom("\xa9alb")
        r["tag_album_artist"] = _atom("aART")
        r["tag_year"]         = _atom("\xa9day")
        r["tag_genre"]        = _atom("\xa9gen")

        trck = t.get("trkn")
        r["tag_track"] = str(trck[0][0]) if trck else None
        r["tag_disc"]  = str(trck[0][1]) if trck and len(trck[0]) > 1 and trck[0][1] else None

        covr = t.get("covr")
        r["has_apic"] = bool(covr)
        if covr:
            img              = covr[0]
            data             = bytes(img)
            r["apic_size_kb"] = round(len(data) / 1024, 1)
            if img.imageformat == mutagen.mp4.MP4Cover.FORMAT_JPEG:
                r["apic_mime"]        = "image/jpeg"
                r["apic_progressive"] = _is_progressive_jpeg(data[:2048])
            else:
                r["apic_mime"] = "image/png"
            r["issues"].extend(_apic_issues(r["apic_mime"], data, r["apic_size_kb"]))

    except Exception as e:
        r["issues"].append(
            f"M4A parse error (moov atom may be at EOF for non-faststart files): {e}"
        )
    return r


_PARSERS = {
    ".mp3":  _parse_mp3,
    ".flac": _parse_flac,
    ".m4a":  _parse_m4a,
    ".mp4":  _parse_m4a,
    ".aac":  _parse_m4a,
}


def _flac_header(path: str) -> dict:
    """STREAMINFO + PICTURE-block presence from raw FLAC bytes. Works on a truncated head,
    where mutagen gives up because the cover block runs past the end of the pull."""
    b = Path(path).read_bytes()
    if b[:4] != b"fLaC" or len(b) < 26:
        return {}
    x = int.from_bytes(b[18:26], "big")
    out = {"rate": x >> 44, "bits": ((x >> 36) & 0x1F) + 1, "has_apic": False}
    i = 4
    while i + 4 <= len(b):
        last, btype, blen = b[i] & 0x80, b[i] & 0x7F, int.from_bytes(b[i + 1:i + 4], "big")
        if btype == 6:
            out["has_apic"] = True
        if last:
            break
        i += 4 + blen
    return out


def audio_info(path: str, ext: str) -> dict:
    """codec / bits / rate / bitrate (bps) from a file head. Unknowns stay None."""
    out = {"codec": ext.lstrip(".").lower(), "bits": None, "rate": None, "bitrate": None}
    if ext == ".flac":
        out.update(_flac_header(path))
        out.pop("has_apic", None)
        return out
    try:
        info = mutagen.File(path).info
        out.update(codec=getattr(info, "codec", None) or out["codec"],
                   bits=getattr(info, "bits_per_sample", None) or None,
                   rate=getattr(info, "sample_rate", None) or None,
                   bitrate=getattr(info, "bitrate", None) or None)
    except Exception:
        pass   # e.g. M4A with the moov atom at the end of the file
    return out


def parse_tags(tmp: Path, ext: str) -> dict:
    fn = _PARSERS.get(ext.lower())
    if not fn:
        return {"issues": [f"unsupported format: {ext}"], "has_apic": False,
                "id3_version": None, "tag_genre": None}
    return fn(str(tmp))


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------

def scan_track(track: dict, tmp_dir: Path) -> tuple[str, dict]:
    path     = track["_data"]
    ext      = track["ext"]
    tmp_file = tmp_dir / f"_tc_{track['_id']}{ext}"
    try:
        if not adb_pull_head(path, tmp_file):
            return path, {
                "error": True, "has_apic": False, "id3_version": None, "tag_genre": None,
                "issues": ["ADB read failed — device disconnected or path changed"],
            }
        result = parse_tags(tmp_file, ext)
        result.update(audio_info(str(tmp_file), ext))
        if ext == ".flac" and not result.get("has_apic"):
            result["has_apic"] = _flac_header(str(tmp_file)).get("has_apic", False)
        result["storage"]  = track.get("storage")
        result["ext"]      = ext
        result["duration"] = track.get("duration_minsec")
        save_thumb(str(tmp_file), ext, path)
        return path, result
    finally:
        tmp_file.unlink(missing_ok=True)


def _art_bytes(path: str, ext: str):
    """First embedded cover from a file head, or None."""
    try:
        if ext == ".flac":   # walk the blocks by hand: mutagen refuses a truncated head
            b, i = Path(path).read_bytes(), 4
            while i + 4 <= len(b):
                last, btype, n = b[i] & 0x80, b[i] & 0x7F, int.from_bytes(b[i + 1:i + 4], "big")
                if btype == 6:
                    return mutagen.flac.Picture(b[i + 4:i + 4 + n]).data
                if last:
                    return None
                i += 4 + n
            return None
        tags = mutagen.File(path).tags or {}
        if ext == ".mp3":
            return next((v.data for k, v in tags.items() if k.startswith("APIC")), None)
        covr = tags.get("covr")
        return bytes(covr[0]) if covr else None
    except Exception:
        return None


def save_thumb(head_path: str, ext: str, device_path: str) -> None:
    """Cache a 160 px cover per album folder (state/thumbs) for the album grid.
    A '.none' marker records folders whose files carry no art, so they aren't re-pulled."""
    import io, os
    out = library_index.thumb_path(device_path)
    if out.exists() or out.with_suffix(".none").exists():
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    data = _art_bytes(head_path, ext)
    try:
        from PIL import Image, ImageFile
        ImageFile.LOAD_TRUNCATED_IMAGES = True
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((160, 160))
        tmp = out.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        im.save(tmp, "JPEG", quality=85)
        os.replace(tmp, out)
    except Exception:
        out.with_suffix(".none").touch()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _key(t: dict) -> tuple:
    """(size, mtime) from the MediaStore snapshot; (None, None) for old snapshots without them."""
    try:
        return int(t["_size"]), int(t["date_modified"])
    except (KeyError, TypeError, ValueError):
        return None, None


def _media_row(t: dict, r: dict) -> dict:
    size, mtime = _key(t)
    bitrate = r.get("bitrate")
    if not bitrate and size and int(t.get("duration") or 0) > 0:
        bitrate = int(size * 8 * 1000 / int(t["duration"]))   # average over the whole file
    return {"path": t["_data"], "size": size, "mtime": mtime, "codec": r.get("codec"),
            "bits": r.get("bits"), "rate": r.get("rate"), "bitrate": bitrate,
            "has_art": int(bool(r.get("has_apic"))), "scanned_at": int(time.time())}


def main(argv: list | None = None) -> None:
    """Flags: --limit N (timing test on the first N files), --full (ignore the cache),
    --kb N (head size to pull, default PULL_KB)."""
    global PULL_KB
    argv = sys.argv[1:] if argv is None else argv
    _opt = lambda f: int(argv[argv.index(f) + 1]) if f in argv else None
    limit, PULL_KB = _opt("--limit"), _opt("--kb") or PULL_KB
    if not SNAPSHOT.exists():
        sys.exit("walkman_snapshot.json not found — run walkman_tree_gen.py first.")

    snapshot: list[dict] = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    old: dict = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except ValueError:
            pass
    cached = {} if "--full" in argv else sync_state.load_media_info(DB)

    def unchanged(t):
        c = cached.get(t["_data"])
        return bool(c) and _key(t)[0] is not None and (c["size"], c["mtime"]) == _key(t) and t["_data"] in old

    changed = [t for t in snapshot if not unchanged(t)]
    # plus one track per album folder that has no cached cover yet
    seen = {library_index.thumb_path(t["_data"]) for t in changed}
    for t in snapshot:
        th = library_index.thumb_path(t["_data"])
        if th not in seen and not th.exists() and not th.with_suffix(".none").exists():
            seen.add(th)
            changed.append(t)
    todo = changed[:limit]
    total = len(todo)
    print(f"Tag-scanning {total} of {len(snapshot)} tracks ({len(snapshot) - len(changed)} unchanged since "
          f"last scan; {PULL_KB} KB per file, {MAX_WORKERS} parallel ADB streams)\n")

    tag_snap: dict[str, dict] = {t["_data"]: old[t["_data"]] for t in snapshot if t["_data"] in old}
    media_rows: list = []
    by_path = {t["_data"]: t for t in todo}
    done = errors = adb_failures = 0
    t0 = time.time()

    with tempfile.TemporaryDirectory(prefix="wlkmn_tag_") as tmp_str:
        tmp_dir = Path(tmp_str)
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            futures = {ex.submit(scan_track, t, tmp_dir): t for t in todo}
            for fut in as_completed(futures):
                path, result = fut.result()
                tag_snap[path] = result
                if not result.get("error"):
                    media_rows.append(_media_row(by_path[path], result))
                done += 1
                if result.get("issues") or result.get("error"):
                    errors += 1
                if result.get("error"):
                    adb_failures += 1
                if done % 25 == 0 or done == total:
                    print(f"  {done}/{total}  issues so far: {errors}", end="\r")

    secs = time.time() - t0
    per = secs / total if total else 0
    print(f"\n\nDone. {total} tracks scanned in {secs:.0f}s ({per:.2f}s/file; "
          f"full library of {len(snapshot)} would take ~{per * len(snapshot) / 60:.0f} min), "
          f"{errors} with issues.\n")

    # 2026-07-28: confirmed live — when ADB drops mid-run (or is already down
    # before this starts), every adb_pull_head() call fails identically and
    # scan_track()'s per-file error path fires for 100% of tracks, but nothing
    # here previously distinguished that from a genuine "no embedded art / no
    # genre" finding. This silently overwrote a real, working tag snapshot
    # with 1420/1420 blank error placeholders and still exited 0. Same
    # loud-warning-instead-of-silent-write pattern as _pass_zero_length's
    # UNRELIABLE check: refuse to replace the snapshot when most of the run
    # never actually read the device.
    if total and adb_failures / total > 0.5:
        sys.exit(
            f"ABORTED — {adb_failures}/{total} track(s) failed with 'ADB read failed' "
            f"(device likely went offline during this run). Not overwriting "
            f"{OUT.name} with unreliable data. Reconnect ADB and try again."
        )
    sync_state.save_media_info(media_rows, DB)

    no_apic   = sum(1 for v in tag_snap.values() if not v.get("has_apic"))
    png       = sum(1 for v in tag_snap.values() if v.get("apic_mime") == "image/png")
    prog      = sum(1 for v in tag_snap.values() if v.get("apic_progressive"))
    big       = sum(1 for v in tag_snap.values() if (v.get("apic_size_kb") or 0) > 90)
    v4        = sum(1 for v in tag_snap.values() if str(v.get("id3_version") or "").endswith(".4"))
    no_header = sum(1 for v in tag_snap.values() if any("no ID3 header" in i for i in v.get("issues", [])))

    genre_dist: dict[str, int] = {}
    for v in tag_snap.values():
        g = (v.get("tag_genre") or "").strip() or "(unset)"
        genre_dist[g] = genre_dist.get(g, 0) + 1

    w = 34
    print(f"{'No embedded art (has_apic=False):':<{w}} {no_apic}")
    print(f"{'No ID3 header at all:':<{w}} {no_header}")
    print(f"{'PNG covers (rejected by ZX500):':<{w}} {png}")
    print(f"{'Progressive JPEG (may not render):':<{w}} {prog}")
    print(f"{'Oversized APIC >90 KB:':<{w}} {big}")
    print(f"{'ID3v2.4 files (BLANK in player):':<{w}} {v4}")

    print(f"\nGenre distribution by TCON frame (top 20):")
    for genre, cnt in sorted(genre_dist.items(), key=lambda x: -x[1])[:20]:
        print(f"  {cnt:>5}  {genre}")

    OUT.write_text(json.dumps(tag_snap, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nTag snapshot  ->  {OUT.name}")
    print("Run snapshot_cross_check.py to cross-reference against caches.")


if __name__ == "__main__":
    main()
