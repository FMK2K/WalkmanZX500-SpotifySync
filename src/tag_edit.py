"""Hands-on tag editing for one track or a whole album (Phase 4).

Flow per file: pull a copy into the system temp folder -> edit it with mutagen -> push it back
with adb_transfer's safe overwrite (sidecar push, verify, swap) -> check size + SHA-256 on the
device. The original on the device is never touched until the verified copy replaces it.

Why the temp folder: mk39_tag_write_gate refuses unmediated genre/artist/... writes to device
files, but lets local prep copies under the temp dir through. A manual edit is exactly that.

Rules kept from the automated passes:
  - genre is fill-only (empty / "Unknown") unless the caller passes overwrite_genre=True
  - MP3 tags are saved as ID3 v2.3 (the ZX500 player shows v2.4 frames as blank)
  - covers go through cover_art (baseline JPEG, <= 500 px, the only kind the player renders)
"""
import posixpath
import tempfile
from pathlib import Path

import mutagen

FIELDS = ("title", "artist", "album", "albumartist", "tracknumber", "discnumber", "date", "genre")
ALBUM_FIELDS = ("artist", "album", "albumartist", "date", "genre", "discnumber")   # shared by every track
INTERNAL = ("/storage/emulated/0/", "/sdcard/")


def read_tags(path) -> dict:
    f = mutagen.File(path, easy=True)
    tags = (f.tags if f is not None else None) or {}
    return {k: (tags.get(k) or [""])[0] for k in FIELDS}


def _empty_genre(g: str) -> bool:
    return not g or g.strip().lower() in ("unknown", "other", "(12)")


def apply(path, changes: dict, *, overwrite_genre: bool = False, cover: bytes = None) -> dict:
    """Write `changes` ({field: value}) into a LOCAL file. Returns what was actually written."""
    f = mutagen.File(path, easy=True)
    if f.tags is None:
        f.add_tags()
    written = {}
    for k, v in changes.items():
        if k not in FIELDS or v is None:
            continue
        old = (f.tags.get(k) or [""])[0]
        if k == "genre" and not overwrite_genre and not _empty_genre(old):
            continue                                       # fill-only unless asked
        if v != old:
            if v:
                f.tags[k] = [v]
            elif k in f.tags:
                del f.tags[k]
            written[k] = v
    ext = Path(path).suffix.lower()
    if ext == ".mp3":
        f.save(v2_version=3)
    else:
        f.save()
    if cover:
        _set_cover(path, ext, cover)
        written["cover"] = f"{len(cover)} bytes"
    return written


def _set_cover(path, ext: str, img: bytes) -> None:
    import cover_art
    if ext == ".mp3":
        from mutagen.id3 import ID3
        id3 = ID3(path)
        id3.delall("APIC")
        id3.add(cover_art.build_apic(img))
        id3.save(v2_version=3)
    elif ext == ".flac":
        from mutagen.flac import FLAC
        a = FLAC(path)
        a.clear_pictures()
        a.add_picture(cover_art.build_flac_picture(img))
        a.save()
    else:
        from mutagen.mp4 import MP4, MP4Cover
        a = MP4(path)
        data, _ = cover_art.normalize_bytes(img)
        a.tags["covr"] = [MP4Cover(data, imageformat=MP4Cover.FORMAT_JPEG)]
        a.save()


def device_target(data_path: str) -> tuple:
    """'/storage/4A21-0000/Music/A/x.flac' -> ('SD card', ['Music', 'A'], 'x.flac')."""
    folder, name = posixpath.split(data_path)
    for root in INTERNAL:
        if data_path.startswith(root):
            return "Internal shared storage", folder[len(root):].strip("/").split("/"), name
    rest = folder.split("/", 3)[3] if folder.count("/") >= 3 else ""
    return "SD card", [p for p in rest.split("/") if p], name


def edit_on_device(data_path: str, changes: dict, *, overwrite_genre=False, cover=None, log=print) -> bool:
    """Pull, edit, safe-push, verify one device file. True when the device copy verified."""
    import adb_transfer as adb
    import config
    import mk37_wiring
    storage, parts, name = device_target(data_path)
    with tempfile.TemporaryDirectory(prefix="walkman_tagedit_") as tmp:
        local = Path(tmp) / name
        adb._adb_cmd(["pull", data_path, str(local)], timeout=300, check=False)
        if not local.exists():
            log(f"[TagEdit] could not pull {data_path}")
            return False
        written = apply(local, changes, overwrite_genre=overwrite_genre, cover=cover)
        if not written:
            log(f"[TagEdit] no change: {name}")
            return True
        adb.copy_file_to_device(local, parts, config.DEVICE_NAME, storage, overwrite=True)
        tier = mk37_wiring._verify_on_device(str(local), "/".join(parts + [name]), storage_name=storage)
    ok = tier in ("SHA256", "SIZE")
    log(f"[TagEdit] {'OK' if ok else 'VERIFY FAILED'} ({tier}) {name}: {written}")
    return ok


def album_changes(tracks: list, shared: dict, renumber: bool) -> list:
    """[(data_path, changes)] for an album edit. `tracks` are snapshot rows in display order."""
    out = []
    for i, r in enumerate(tracks, 1):
        ch = {k: v for k, v in shared.items() if k in ALBUM_FIELDS}
        if renumber:
            ch["tracknumber"] = f"{i}/{len(tracks)}"
        out.append((r["_data"], ch))
    return out


# ── Lookup picker: candidates only, nothing is applied without a click ─────

def lookup(artist: str, album: str) -> list:
    """[{source, artist, album, date, genre, tracks, cover_url}] from Deezer and MusicBrainz."""
    import requests
    out = []
    try:
        d = requests.get("https://api.deezer.com/search/album",
                         params={"q": f'artist:"{artist}" album:"{album}"'}, timeout=12).json()
        for a in (d.get("data") or [])[:5]:
            full = requests.get(f"https://api.deezer.com/album/{a['id']}", timeout=12).json()
            out.append({"source": "Deezer", "artist": a.get("artist", {}).get("name", ""),
                        "album": a.get("title", ""), "date": (full.get("release_date") or "")[:4],
                        "genre": ", ".join(g["name"] for g in (full.get("genres") or {}).get("data", [])[:1]),
                        "tracks": full.get("nb_tracks"), "cover_url": a.get("cover_xl") or a.get("cover_big")})
    except Exception:
        pass
    try:
        d = requests.get("https://musicbrainz.org/ws/2/release/", timeout=12,
                         params={"query": f'release:"{album}" AND artist:"{artist}"', "fmt": "json", "limit": 5},
                         headers={"User-Agent": "WalkmanSync/1.0 (personal library tool)"}).json()
        for rel in d.get("releases", []):
            mbid = rel.get("release-group", {}).get("id")
            out.append({"source": "MusicBrainz", "album": rel.get("title", ""),
                        "artist": "".join(c.get("name", "") + c.get("joinphrase", "")
                                          for c in rel.get("artist-credit", [])),
                        "date": (rel.get("date") or "")[:4], "genre": "", "tracks": rel.get("track-count"),
                        "cover_url": f"https://coverartarchive.org/release-group/{mbid}/front-500" if mbid else None})
    except Exception:
        pass
    return out


def fetch_cover(url: str):
    import requests
    try:
        r = requests.get(url, timeout=15)
        return r.content if r.ok and len(r.content) > 2000 else None
    except Exception:
        return None
