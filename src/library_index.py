"""Read-only library views over state/walkman_snapshot.json plus the header facts that
walkman_tag_scan stores in sync_state's media_info table (never touches the device)."""
import datetime
import json

import config
import sync_state

SNAPSHOT = config.BASE_DIR / "walkman_snapshot.json"
LOSSLESS = {"flac", "alac", "wav", "aiff", "ape", "wv", "dsf", "dff"}


def load() -> list:
    try:
        rows = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(rows, list):
        return []
    media = sync_state.load_media_info()
    for r in rows:
        m = media.get(r.get("_data"))
        if m:
            r.update(codec=m["codec"], bits=m["bits"], rate=m["rate"], bitrate=m["bitrate"],
                     has_art=m["has_art"])
    return rows


def age() -> str:
    try:
        return datetime.datetime.fromtimestamp(SNAPSHOT.stat().st_mtime).strftime("%Y-%m-%d")
    except OSError:
        return "never"


def is_hires(r: dict) -> bool:
    """Lossless and above CD quality: more than 16-bit or more than 48 kHz."""
    lossless = (r.get("codec") or (r.get("ext") or "").lstrip(".")) in LOSSLESS
    return lossless and ((r.get("bits") or 0) > 16 or (r.get("rate") or 0) > 48000)


def quality(r: dict) -> str:
    """'24/96' for lossless, '320k' for lossy, '' before the header scan has seen the file."""
    if r.get("bits") and r.get("rate"):
        return f"{r['bits']}/{r['rate'] / 1000:g}"
    if r.get("bitrate"):
        return f"{round(r['bitrate'] / 1000)}k"
    return ""


def _fmt(r: dict) -> str:
    return " ".join(filter(None, ((r.get("ext") or "").lstrip(".").upper(), quality(r))))


def songs(rows: list, hires_only: bool = False) -> list:
    return sorted((r.get("title") or "", r.get("artist") or "", r.get("album") or "",
                   _fmt(r), r.get("duration_minsec") or "", r.get("_data") or "")
                  for r in rows if not hires_only or is_hires(r))


def albums(rows: list) -> list:
    grouped: dict = {}
    for r in rows:
        key = (r.get("album") or "", r.get("album_artist") or r.get("artist") or "")
        grouped.setdefault(key, []).append(r)
    return sorted((al, ar, len(rs), "/".join(sorted({(x.get("ext") or "").lstrip(".").upper() for x in rs})))
                  for (al, ar), rs in grouped.items())


def artists(rows: list) -> list:
    grouped: dict = {}
    for r in rows:
        grouped.setdefault(r.get("album_artist") or r.get("artist") or "", []).append(r)
    return sorted((a, len({x.get("album") for x in rs}), len(rs)) for a, rs in grouped.items())


def counts(rows: list) -> dict:
    return {"All Songs": len(rows), "Albums": len(albums(rows)), "Artists": len(artists(rows)),
            "Hi-Res": sum(map(is_hires, rows))}


def scanned(rows: list) -> int:
    """How many rows have header facts (the Hi-Res page is only as complete as this)."""
    return sum(1 for r in rows if r.get("bits") or r.get("bitrate"))


# ── Phase 3: thumbnails, playlist/favorite membership, search, inspector ─────

THUMBS = config.STATE_DIR / "thumbs"
PLAN = config.STATE_DIR / "favorites_playlists_plan.json"
_ROOTS = (("/storage/emulated/0/", "Internal shared storage/"), ("/sdcard/", "Internal shared storage/"))


def thumb_path(data_path: str):
    """One cached cover per album folder: state/thumbs/<hash of the folder>.jpg."""
    import hashlib
    import posixpath
    folder = posixpath.dirname(data_path or "")
    return THUMBS / (hashlib.sha1(folder.encode("utf-8")).hexdigest()[:16] + ".jpg")


def device_key(data_path: str) -> str:
    """'/storage/4A21-0000/Music/x.flac' -> 'SD card/Music/x.flac' (the favorites plan's format)."""
    for prefix, name in _ROOTS:
        if data_path.startswith(prefix):
            return name + data_path[len(prefix):]
    parts = data_path.split("/", 3)          # ['', 'storage', '<id>', rest]
    return "SD card/" + parts[3] if len(parts) == 4 and parts[1] == "storage" else data_path


def memberships() -> dict:
    """{device_key: {"favorite": bool, "playlists": [names]}} from the favorites/playlists plan."""
    try:
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

    def keys(entries):
        for e in entries:
            d = e.get("device") or {}
            if d.get("filename"):
                yield "/".join([d.get("storage", ""), *d.get("parts", []), d["filename"]])
    out: dict = {}
    for k in keys(plan.get("favorites", {}).get("resolved", [])):
        out.setdefault(k, {"favorite": False, "playlists": []})["favorite"] = True
    for name, pl in plan.get("playlists", {}).items():
        for k in keys(pl.get("resolved", [])):
            out.setdefault(k, {"favorite": False, "playlists": []})["playlists"].append(name)
    return out


def search(rows: list, q: str) -> list:
    """Global search: (Type, Name, Detail) for matching artists, albums and songs."""
    q = (q or "").lower().strip()
    if not q:
        return []
    hit = lambda *xs: q in " ".join(x or "" for x in xs).lower()
    out = [("Artist", a, f"{n_al} albums, {n} tracks") for a, n_al, n in artists(rows) if hit(a)]
    out += [("Album", al, f"{ar} · {n} tracks · {fmt}") for al, ar, n, fmt in albums(rows) if hit(al, ar)]
    out += [("Song", t, f"{ar} · {al}") for t, ar, al, *_ in songs(rows) if hit(t)]
    return out


def _album_key(r: dict) -> tuple:
    return r.get("album") or "", r.get("album_artist") or r.get("artist") or ""


def album_tiles(rows: list) -> list:
    """albums() rows plus one track path per album (its cover is the album's thumbnail)."""
    first: dict = {}
    for r in rows:
        first.setdefault(_album_key(r), r.get("_data") or "")
    return [(al, ar, n, fmt, first[(al, ar)]) for al, ar, n, fmt in albums(rows)]


def inspect_album(rows: list, album: str, artist: str, members: dict) -> list:
    rs = [r for r in rows if _album_key(r) == (album, artist)]
    ms = [members.get(device_key(r.get("_data") or ""), {}) for r in rs]
    shell = cassette_identity(f"{rs[0].get('artist') or ''}|{album}", thumb_path(rs[0].get("_data") or "")) if rs else None
    return [("Album", album), ("Artist", artist), ("Tracks", len(rs)),
            ("Cassette", shell),
            ("Formats", ", ".join(sorted({_fmt(r) for r in rs}))),
            ("Hi-Res tracks", sum(map(is_hires, rs))),
            ("Storage", ", ".join(sorted({"SD card" if r.get("storage") == "sd" else "Internal" for r in rs}))),
            ("Favorites", sum(bool(m.get("favorite")) for m in ms)),
            ("Playlists", ", ".join(sorted({p for m in ms for p in m.get("playlists", [])})) or "none")]


# ── Phase 6: one identity across PC and device (mirrors android/.../CassetteView + ColorExtract) ──

def _java_hash(s: str) -> int:
    """java.lang.String.hashCode (UTF-16 code units, 32-bit signed)."""
    h = 0
    for unit in s.encode("utf-16-be").hex(" ", 2).split():
        h = (31 * h + int(unit, 16)) & 0xFFFFFFFF
    return h - (1 << 32) if h >= 1 << 31 else h


def _java_next_float(seed: int) -> float:
    """First nextFloat() of java.util.Random(seed)."""
    mask = (1 << 48) - 1
    s = (seed ^ 0x5DEECE66D) & mask
    s = (s * 0x5DEECE66D + 0xB) & mask
    return (s >> (48 - 24)) / float(1 << 24)


def cassette_identity(album_key: str, cover_path=None) -> tuple:
    """('#rrggbb' shell tint, shell opacity 0..1) exactly as the Walkman Skin app rolls it.
    album_key is 'artist|album' (the playing track's artist). The tint follows ColorExtract.from:
    the most saturated mid-bright pixel of a 24x24 downscale, or the average for washed-out covers.
    (Android's bilinear downscale and PIL's differ slightly, so the tint can be a near neighbour.)"""
    import colorsys
    alpha = 0.66 + _java_next_float(_java_hash(album_key)) * (0.90 - 0.66)
    tint = (0x9A, 0xA3, 0xAC)   # Hi-Fi Silver, as when there is no art
    if cover_path and cover_path.exists():
        try:
            from PIL import Image
            px = list(Image.open(cover_path).convert("RGB").resize((24, 24), Image.BILINEAR).getdata())
            best, score = None, -1.0
            for c in px:
                _, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in c))
                sc = s * (1 - abs(v - 0.6))
                if sc > score:
                    best, score = c, sc
            avg = tuple(sum(c[i] for c in px) // len(px) for i in range(3))
            tint = best if score > 0.08 else avg
        except Exception:
            pass
    return "#%02x%02x%02x" % tint, round(alpha, 3)


def find(rows: list, data_path: str):
    return next((r for r in rows if r.get("_data") == data_path), None)


def inspect(r: dict, members: dict) -> list:
    """(label, value) pairs for the inspector panel."""
    m = members.get(device_key(r.get("_data") or ""), {})
    return [("Title", r.get("title")), ("Artist", r.get("artist")), ("Album", r.get("album")),
            ("Album artist", r.get("album_artist")), ("Track", r.get("track")), ("Year", r.get("year")),
            ("Genre", r.get("genre")), ("Format", _fmt(r) + ("  (Hi-Res)" if is_hires(r) else "")),
            ("Cover art", {1: "embedded", 0: "none"}.get(r.get("has_art"), "not scanned")),
            ("Storage", "SD card" if r.get("storage") == "sd" else "Internal"),
            ("Cassette", cassette_identity(f"{r.get('artist') or ''}|{r.get('album') or ''}",
                                           thumb_path(r.get("_data") or ""))),
            ("Favorite", "yes" if m.get("favorite") else "no"),
            ("Playlists", ", ".join(m.get("playlists", [])) or "none"),
            ("Path", r.get("_data"))]
