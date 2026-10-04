"""
spotify_scrape_fallback.py -- no-Spotify-Developer-API fallback for resolving
a pasted Spotify link (track/album/playlist) into track dicts shaped like
spotify_client._parse_track()'s output.

Fallback only. The primary path for the link-sync feature is spotipy
(spotify_client.get_spotify_client() + get_track/get_album_tracks/
get_playlist_tracks). Use this module only when that path is unavailable.

Built from a sandbox bakeoff (findings.md 2026-10-04) of 3 no-API-key routes:
  - oEmbed: too little data (title + thumbnail only), not used here
  - open.spotify.com/embed/{kind}/{id}'s server-rendered __NEXT_DATA__ JSON:
    the real source used below -- no auth, no login
  - an AI inquiry: confirmed unreliable/non-functional, not used

Confirmed, surfaced-not-hidden limitations:
  - a bare track's embed JSON carries no album at all -> backfilled via
    Deezer's free keyless search (see _deezer_album_lookup)
  - playlist tracklist items carry no album field either -> same backfill,
    once per track
  - playlists hard-cap at 100 tracks via this endpoint, no pagination exists
    (confirmed empirically: offset/page query params are silently ignored)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, str(Path(__file__).parent))
import requests

log = logging.getLogger(__name__)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

_URL_RE = re.compile(
    r"open\.spotify\.com/(?:intl-[a-z]{2}(?:-[A-Z]{2})?/)?(track|album|playlist)/([A-Za-z0-9]+)",
    re.I,
)
_URI_RE = re.compile(r"spotify:(track|album|playlist):([A-Za-z0-9]+)", re.I)
_NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

# Keyword pre-filter only -- the authoritative check is record_type/nb_tracks
# in _deezer_album_lookup. This just skips an obvious bad candidate early.
_BAD_ALBUM_HINT = re.compile(
    r"(remix|acoustic|live|karaoke|instrumental|deluxe|edit|radio\s*edit|"
    r"sped\s*up|slowed)", re.I,
)


def parse_spotify_link(text: str) -> tuple[str, str] | None:
    text = (text or "").strip()
    m = _URL_RE.search(text) or _URI_RE.search(text)
    if not m:
        return None
    return m.group(1).lower(), m.group(2)


def _embed_scrape(kind: str, sid: str) -> dict:
    """Fetch open.spotify.com/embed/{kind}/{id} and return its entity dict.
    Raises RuntimeError with a human-readable reason on any failure."""
    url = f"https://open.spotify.com/embed/{kind}/{sid}"
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=10)
        r.raise_for_status()
    except Exception as e:
        raise RuntimeError(f"could not fetch {url}: {e}") from e
    m = _NEXT_DATA_RE.search(r.text)
    if not m:
        raise RuntimeError("no __NEXT_DATA__ in embed page (markup changed?)")
    try:
        return json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except Exception as e:
        raise RuntimeError(f"unexpected embed JSON shape: {e}") from e


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").lower().strip())


def _artist_match(query_artist: str, candidate_artist: str) -> bool:
    """Same spirit as genre_client._deezer()'s confidence check: short names
    need an exact match, longer names accept substring/50%-token-overlap."""
    q, c = _norm(query_artist), _norm(candidate_artist)
    if len(q.replace(" ", "")) <= 4:
        return q == c
    q_tok, c_tok = set(q.split()), set(c.split())
    overlap = q_tok & c_tok
    return q in c or c in q or (bool(overlap) and len(overlap) / max(len(q_tok), 1) >= 0.5)


def _deezer_album_lookup(artist: str, title: str) -> dict | None:
    """Freeform search (Deezer's field:"value" advanced syntax returns 0
    results as of this writing -- confirmed against several known pairs,
    not a quoting bug on our end). Prefers a candidate whose album is a real
    studio album (record_type == "album", nb_tracks > 1) over a single/
    remix sharing the track's own name. Returns None on no confident match
    -- callers must leave the album blank rather than guess wrong."""
    try:
        r = requests.get("https://api.deezer.com/search/track",
                          params={"q": f"{artist} {title}", "limit": 10}, timeout=8)
        if r.status_code == 429:
            time.sleep(2)
            r = requests.get("https://api.deezer.com/search/track",
                              params={"q": f"{artist} {title}", "limit": 10}, timeout=8)
        r.raise_for_status()
        candidates = [c for c in r.json().get("data", [])
                      if _artist_match(artist, c.get("artist", {}).get("name", ""))]
    except Exception as e:
        log.debug(f"  [DeezerFallback] search failed for {artist!r} - {title!r}: {e}")
        return None
    if not candidates:
        return None

    # de-dup by album id, cheap pre-filter first, then confirm via record_type
    seen_albums, ordered = set(), []
    for c in candidates:
        aid = c.get("album", {}).get("id")
        if aid and aid not in seen_albums:
            seen_albums.add(aid)
            ordered.append(c)
    ordered.sort(key=lambda c: bool(_BAD_ALBUM_HINT.search(c["album"]["title"])))

    # ponytail: record_type=="album" is a cheap, mostly-reliable real-album
    # signal (verified against several songs incl. Scorpion/Lover/GUTS), but
    # it is NOT bulletproof -- confirmed failure case: "Shape of You" has so
    # much Deezer karaoke/cover/parody noise that a non-canonical compilation
    # ("There You Are") also satisfies record_type=="album" + nb_tracks>1 and
    # outranks the real "÷ (Divide)" album, which doesn't even appear in the
    # top 25 search results. Chasing this with more keyword filtering is an
    # unbounded game (this codebase's own catalog_fill_scoped._BAD_ALBUM list
    # already shows where that road leads) -- ceiling accepted; upgrade path
    # if it matters is cross-checking against MusicBrainz's release-group API
    # for a second independent vote, not a bigger regex.
    for c in ordered:
        aid = c["album"]["id"]
        try:
            ar = requests.get(f"https://api.deezer.com/album/{aid}", timeout=8)
            ar.raise_for_status()
            album = ar.json()
        except Exception:
            continue
        if album.get("record_type") == "album" and album.get("nb_tracks", 0) > 1:
            return {"album_name": album["title"], "album_id": str(aid),
                     "record_type": album.get("record_type"), "nb_tracks": album.get("nb_tracks"),
                     "cover": album.get("cover_xl") or album.get("cover_big") or "",
                     "year": (album.get("release_date") or "")[:4]}

    log.debug(f"  [DeezerFallback] no confident album (non-single) match for {artist!r} - {title!r}")
    return None


def _cover_url(entity: dict) -> str:
    images = (entity.get("visualIdentity") or {}).get("image", [])
    if not images:
        return ""
    return max(images, key=lambda i: i.get("maxWidth", 0)).get("url", "")


def _track_dict(sid: str, title: str, artists: list[str], album: str, album_id: str,
                 year: str, track_number: int, cover: str, duration_ms: int = 0) -> dict:
    return {
        "id": sid, "title": title, "artists": artists,
        "artist": artists[0] if artists else "Unknown",
        "album": album, "album_id": album_id,
        "album_artist": artists[0] if artists else "Unknown",
        "spotify_year": year, "track_number": str(track_number), "disc_number": "1",
        "compilation": False, "genre": "", "release_year": "", "is_liked": False,
        "isrc": "", "album_image": cover, "duration_ms": duration_ms,
    }


def resolve_link(kind: str, sid: str, album_backfill: bool = True) -> dict:
    """Returns {"ok": True, "tracks": [...], "warnings": [...]} or
    {"ok": False, "error": "..."}"""
    try:
        entity = _embed_scrape(kind, sid)
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}

    warnings: list[str] = []

    if kind == "track":
        artists = [a["name"] for a in entity.get("artists", [])] or ["Unknown"]
        year = (entity.get("releaseDate") or {}).get("isoString", "")[:4]
        album_name, album_id = "", ""
        if album_backfill:
            hit = _deezer_album_lookup(artists[0], entity.get("name", ""))
            if hit:
                album_name, album_id = hit["album_name"], hit["album_id"]
            else:
                warnings.append(
                    f"no confident album match for {artists[0]} - {entity.get('name', '')}; "
                    f"album left blank"
                )
        track = _track_dict(entity["id"], entity.get("name", ""), artists,
                             album_name, album_id, year, 1, _cover_url(entity),
                             duration_ms=entity.get("duration", 0))
        return {"ok": True, "tracks": [track], "warnings": warnings, "name": entity.get("name", "")}

    # album / playlist
    tracklist = entity.get("trackList", [])
    if kind == "playlist" and len(tracklist) == 100:
        warnings.append(
            "playlist trackList == exactly 100 -- this is the embed page's hard "
            "cap (no pagination exists); tracks beyond #100 are not visible to "
            "this fallback path."
        )

    album_cover = _cover_url(entity) if kind == "album" else ""
    album_year = (entity.get("releaseDate") or {}).get("isoString", "")[:4] if kind == "album" else ""

    def _resolve_item(idx_item):
        idx, item = idx_item
        subtitle = item.get("subtitle", "") or ""
        artists = [a.strip() for a in subtitle.split(",") if a.strip()] or ["Unknown"]
        sid_ = item["uri"].split(":")[-1]
        if kind == "album":
            album_name, album_id, cover, year = entity.get("name", ""), entity["id"], album_cover, album_year
        elif album_backfill:
            hit = _deezer_album_lookup(artists[0], item.get("title", ""))
            if hit:
                album_name, album_id, cover, year = hit["album_name"], hit["album_id"], hit.get("cover", ""), hit.get("year", "")
            else:
                album_name, album_id, cover, year = "", "", "", ""
        else:
            album_name, album_id, cover, year = "", "", "", ""
        return idx, _track_dict(sid_, item.get("title", ""), artists, album_name,
                                 album_id, year, idx + 1, cover,
                                 duration_ms=item.get("duration", 0))

    tracks: list[dict | None] = [None] * len(tracklist)
    if kind == "album" or not album_backfill:
        for idx, item in enumerate(tracklist):
            _, t = _resolve_item((idx, item))
            tracks[idx] = t
    else:
        # playlist with backfill: parallelize the per-track Deezer lookups --
        # polite worker count, this is a free keyless API, not ours to abuse.
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(_resolve_item, (idx, item)) for idx, item in enumerate(tracklist)]
            for fut in as_completed(futures):
                idx, t = fut.result()
                tracks[idx] = t
        missing = [t for t in tracks if not t.get("album")]
        if missing:
            warnings.append(f"{len(missing)}/{len(tracks)} playlist track(s) got no confident album match")

    return {"ok": True, "tracks": tracks, "warnings": warnings, "name": entity.get("name", "")}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="Spotify track/album/playlist link or URI")
    ap.add_argument("--dry-run", action="store_true", help="print only, no side effects (default: on -- this module never downloads)")
    ap.add_argument("--no-album-backfill", action="store_true")
    args = ap.parse_args()

    parsed = parse_spotify_link(args.url)
    if not parsed:
        print(f"Could not parse a track/album/playlist link from: {args.url!r}", file=sys.stderr)
        return 1
    kind, sid = parsed
    print(f"[ScrapeFallback] {kind}:{sid}")
    result = resolve_link(kind, sid, album_backfill=not args.no_album_backfill)
    if not result["ok"]:
        print(f"FAILED: {result['error']}", file=sys.stderr)
        return 1
    for t in result["tracks"][:40]:
        print(f"  {t['track_number']:>3}  {t['artist']} - {t['title']}  "
              f"[{t['album'] or '(album unknown)'}]")
    if len(result["tracks"]) > 40:
        print(f"  ... ({len(result['tracks'])} total)")
    for w in result["warnings"]:
        print(f"WARNING: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
