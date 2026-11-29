"""
walkman_link_sync.py -- Task 41: paste a Spotify track/album/public-playlist
link, sync just that scope to the Walkman.

Primary path: spotify_client's real spotipy OAuth client (get_track /
get_album_tracks / get_playlist_tracks+get_playlist_name).
Fallback: spotify_scrape_fallback.resolve_link() (Task 43) when spotipy auth
fails, errors, or --force-fallback is passed. OFFLINE_MODE is irrelevant here
-- there's no offline-export data for a link the user hasn't already synced,
so this always needs one of the two live paths.

Pipeline once tracks are resolved:
  1. genre_client.enrich_metadata() -- the same call the legacy pipeline
     already uses before download (walkman_sync.py:412), NOT the
     MK38.0-guarded per-album consensus pass (meaningless/risky for one
     link's own handful of tracks -- see task_plan.md Task 41 41.3b).
  2. blank-album guard -- only the scrape fallback can hand us album=""
     (spotipy never does); default it to the track's own title so
     downloader.py's `f"{artist} - {album}"` folder-name pattern doesn't
     produce a broken "Artist - " folder (confirmed real, not theoretical).
  3. song-by-song device check -- a track already on the device (e.g. the
     user previously synced ONE song off an album by its own track link,
     then later pastes the whole album link) is never seen by
     downloader.run_downloads() at all (its own has_track() check silently
     skips it from the whole pipeline, tagging included). Checking per-track
     here instead -- rather than trusting a bulk/album-level "is this album
     already done" guess -- means an already-present track gets RE-TAGGED
     with the freshly-resolved metadata (genre in particular, since that's
     exactly what the album-wise download path was found to drop -- see
     downloader._build_genre_by_title_lookup) instead of being silently
     left as-is, and the album's remaining, genuinely-missing tracks still
     get filled in normally. This is what actually "fills the gap" for a
     partially-synced album, not just a presence check.
     DURATION VERIFICATION: an (artist,title)-normalized text match alone
     cannot tell a mislabeled/wrong recording sharing the same title from
     the real track -- this project has a documented incident of exactly
     that (duration_verify_categorize.py's "Brent Faiyaz 'Rolling Stone'
     was actually The Weeknd's track of the same title"). Every text match
     here is now additionally confirmed by comparing the on-device file's
     REAL audio duration (not just its tag data) against the resolved
     track's known duration before it's trusted -- for RETAG specifically,
     this matters doubly: retagging a wrongly-matched file would overwrite
     a DIFFERENT song's tags with the wrong metadata, actively corrupting
     it, not just skipping a download. A duration mismatch is treated as
     "not actually present" (falls through to normal download) rather than
     silently accepted. NOTE on scope: this closes the gap for every check
     in THIS file (retag-detection, playlist M3U8 matching). It does NOT
     reach downloader.py's own has_track()/AlbumEntry (used by every other
     download-skip decision in the whole app) -- that index structurally
     only stores a set of matched title keys, not which file/duration
     backs each one, so it can't do this check without a larger, separate
     indexing change. Flagged, not silently left out -- see task_plan.md.
  4. downloader.run_downloads() for whatever's still missing -- the same
     download+tag+transfer primitive every other scoped tool in this repo
     already uses.
  5. playlist links only: resolve each track to its on-device file and
     push one M3U8, same mechanism + same manual-rescan caveat as the rest
     of this app's playlist sync (walkman_playlist_import.py).
"""
from __future__ import annotations

import argparse
import logging
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import adb_transfer as adb
import config
import downloader
import format_target
import genre_client as gc
import spotify_scrape_fallback as fallback
import walkman_dedup as wd
import walkman_playlist_import as wpi

log = logging.getLogger(__name__)
parse_spotify_link = fallback.parse_spotify_link  # one parser, not two


def _fetch_primary(kind: str, sid: str) -> dict:
    """Try the real spotipy path. Returns the same {"ok","tracks","warnings",
    "name"} shape as spotify_scrape_fallback.resolve_link(). Raises on any
    failure (missing creds, OAuth error, private/deleted playlist) -- the
    caller decides whether to fall back."""
    import spotify_client as sc
    sp = sc.get_spotify_client()
    if kind == "track":
        t = sc.get_track(sp, sid)
        return {"ok": True, "tracks": [t], "warnings": [], "name": t["title"]}
    if kind == "album":
        tracks = sc.get_album_tracks(sp, sid)
        name = tracks[0]["album"] if tracks else sid
        return {"ok": True, "tracks": tracks, "warnings": [], "name": name}
    # playlist -- fetch the name first so a private/deleted playlist raises
    # loudly here instead of get_playlist_tracks' silent 403->[] path
    name = sc.get_playlist_name(sp, sid)
    tracks = sc.get_playlist_tracks(sp, sid)
    warnings = [] if tracks else [f"playlist '{name}' resolved but has 0 tracks"]
    return {"ok": True, "tracks": tracks, "warnings": warnings, "name": name}


def resolve(kind: str, sid: str, force_fallback: bool = False) -> tuple[dict, str]:
    """Returns (result_dict, source) where source is "spotipy" or
    "scrape-fallback"."""
    if not force_fallback:
        try:
            return _fetch_primary(kind, sid), "spotipy"
        except Exception as e:
            log.warning(f"  [LinkSync] spotipy path failed ({e}) -- falling back to scrape")
    return fallback.resolve_link(kind, sid), "scrape-fallback"


# Task 44: moved to device_library so has_track() can share them.
from device_library import _local_duration_s, _duration_matches  # noqa: E402


def _device_duration_matches(ref: dict, track: dict) -> bool:
    """Cheap header-only pull (same approach duration_verify.py uses --
    ID3/FLAC metadata + enough of the audio stream for mutagen to read
    length lives at the start of the file, no full-file transfer needed)
    to confirm a text-matched device file's real duration before trusting
    the match. Fails open on any pull/read problem -- never let a
    plumbing hiccup turn a real match into a false negative."""
    expected_ms = track.get("duration_ms", 0)
    if not expected_ms:
        return True
    tmp = Path(tempfile.mkdtemp())
    hdr = tmp / ref["filename"]
    try:
        ok = adb.read_file_header_from_device(
            src_parts=ref["parts"], filename=ref["filename"], dest_local=hdr,
            device_name=config.DEVICE_NAME, storage_name=ref["storage"],
        )
        if not (ok and hdr.exists()):
            return True
        return _duration_matches(_local_duration_s(hdr), expected_ms)
    except Exception:
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _resolve_to_device(tracks: list[dict]) -> list[dict]:
    """(artist,title)-normalized match against a fresh device scan -- the
    same heuristic cli_runner.py's build-favorites-playlists-plan already
    uses (cli_runner.py ~661-677), kept local here rather than imported
    since that one is a private inline closure inside a much bigger
    function, not a reusable export. A text match is only trusted after
    _device_duration_matches() confirms the real audio length agrees --
    see the module docstring's DURATION VERIFICATION note."""
    files, _ = wd._bulk_device_scan(wd._default_storages())
    index: dict[tuple[str, str], dict] = {}
    for f in files:
        parts = f["parts"]
        album_folder = parts[-1] if parts else ""
        stem = f["filename"].rsplit(".", 1)[0]
        bits = [b.strip() for b in stem.split(" - ")]
        # strip a leading "NN " track-number prefix from the title segment --
        # matches cli_runner.py's build-favorites-playlists-plan matcher
        # exactly (cli_runner.py ~649); dropping this step is a real miss,
        # not a style choice, since most files ARE named "... - NN Title.ext"
        title = re.sub(r"^\d{1,3}\s+", "", bits[-1]).strip() if bits else stem
        artist = bits[0] if len(bits) >= 3 else ""
        ref = {"storage": f["storage"], "parts": parts, "filename": f["filename"]}
        # wd._norm() (not a plain lower+strip-punctuation norm) is required
        # here: confirmed live on this exact playlist that a naive normalizer
        # drops accented characters instead of folding them to ASCII
        # ("Compliqué" -> "compliqu", "Complique" -> "complique" -- two
        # DIFFERENT keys for the same word), which was silently eating most
        # of this project's French-titled tracks. wd._strip_feat() closes
        # the second real miss found alongside it: the on-device filename's
        # title segment often carries a "(feat. X)" collaborator credit the
        # resolved Spotify/Deezer title doesn't (or vice versa) -- stripping
        # it from both sides before comparing is what the project's own
        # dedup code already does for the same reason.
        title_key = wd._norm(wd._strip_feat(title))
        for guess in {artist, album_folder}:
            if guess:
                index.setdefault((wd._norm(guess), title_key), ref)

    resolved = []
    for t in tracks:
        key = (wd._norm(t["artist"]), wd._norm(wd._strip_feat(t["title"])))
        hit = index.get(key)
        entry = {"artist": t["artist"], "title": t["title"]}
        if hit and _device_duration_matches(hit, t):
            entry["device"] = hit
        elif hit:
            log.warning(
                f"  [LinkSync] '{t['artist']} - {t['title']}' matched a device "
                f"file by name but its real duration doesn't agree -- likely a "
                f"mislabeled/different recording (cover, remix, or an unrelated "
                f"song sharing this title). Treating as NOT present rather than "
                f"risk touching the wrong file."
            )
        resolved.append(entry)
    return resolved


def _retag_existing_on_device(ref: dict, track: dict) -> bool:
    """Pull an already-on-device file, re-tag it with the freshly-resolved
    metadata via downloader._tag_file() -- the exact same tag-writing path
    (incl. cover-art embed + the v2.3-safe ID3 save) a fresh download would
    have used, so a retag produces a byte-identical outcome to what the
    track would have gotten if it hadn't already been on the device -- then
    safe-overwrite push it back. Same pull/modify/push + failed-push
    recovery-stash pattern walkman_year_backfill.py already uses (never
    risk losing the only valid copy on a failed push; see that file's
    "KLINK favorited-FLAC" incident note).

    Re-verifies duration against the FULL pulled file (strictly more
    trustworthy than _resolve_to_device()'s header-only pre-check, and
    nearly free since the file is already local for tagging) before
    touching any tags -- belt-and-suspenders: retagging a wrongly-matched
    file wouldn't just skip a download, it would overwrite a DIFFERENT
    song's metadata with the wrong one, actively corrupting it."""
    tmp = Path(tempfile.mkdtemp())
    lp = tmp / ref["filename"]
    pushed_ok = False
    try:
        ok = adb.read_file_from_device(
            src_parts=ref["parts"], filename=ref["filename"], dest_local=lp,
            device_name=config.DEVICE_NAME, storage_name=ref["storage"],
        )
        if not (ok and lp.exists()):
            log.warning(f"  [LinkSync] retag: could not pull {ref['filename']!r}")
            return False
        if not _duration_matches(_local_duration_s(lp), track.get("duration_ms", 0)):
            log.warning(
                f"  [LinkSync] retag ABORTED for {ref['filename']!r}: pulled file's "
                f"real duration doesn't match '{track['artist']} - {track['title']}' -- "
                f"this looks like a different recording sharing the same name, not a "
                f"mislabeling-fix candidate. Tags left untouched."
            )
            return False
        tagged = downloader._tag_file(lp, track)
        pushed_ok = bool(adb.copy_file_to_device(
            src=tagged, dest_parts=ref["parts"], device_name=config.DEVICE_NAME,
            storage_name=ref["storage"], overwrite=True,
        ))
        return pushed_ok
    except Exception as e:
        log.warning(f"  [LinkSync] retag failed for {ref['filename']!r}: {e}")
        return False
    finally:
        if not pushed_ok and lp.exists():
            try:
                rec = config.BASE_DIR / "link_sync_retag_recovery"
                rec.mkdir(exist_ok=True)
                shutil.copy2(lp, rec / ref["filename"])
                log.warning(f"  [LinkSync] push failed -- stashed valid retagged copy to {rec / ref['filename']}")
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


def _write_playlist_m3u8(name: str, tracks: list[dict], storage: str) -> None:
    resolved = _resolve_to_device(tracks)
    matched = [r for r in resolved if r.get("device")]
    if not matched:
        log.warning(
            f"  [LinkSync] playlist '{name}': 0/{len(tracks)} track(s) found on "
            f"device after transfer -- no M3U8 written"
        )
        return
    content = wpi.build_m3u8(matched)
    fname = wpi._sanitize(name) + ".m3u8"
    adb.write_text_file_to_device(
        content=content, dest_parts=[config.MUSIC_ROOT], filename=fname,
        device_name=config.DEVICE_NAME, storage_name=storage,
    )
    log.info(f"  [LinkSync] wrote {fname} ({len(matched)}/{len(tracks)} tracks matched on device)")
    log.info(
        "  [LinkSync] Trigger a device 'Update database' rescan (Library -> "
        "refresh icon -> YES) to import this playlist -- the same manual step "
        "every playlist sync in this app needs (favsync has the same caveat)."
    )


def sync_link(url: str, *, dry_run: bool = False, force_fallback: bool = False,
              storage: str = "SD card") -> int:
    parsed = parse_spotify_link(url)
    if not parsed:
        log.error(f"Could not parse a track/album/playlist link from: {url!r}")
        return 1
    kind, sid = parsed

    try:
        result, source = resolve(kind, sid, force_fallback=force_fallback)
    except Exception as e:
        log.error(f"  [LinkSync] could not resolve {kind}:{sid} via spotipy OR scrape fallback: {e}")
        return 1
    if not result["ok"]:
        log.error(f"  [LinkSync] could not resolve {kind}:{sid} ({source}): {result.get('error')}")
        return 1

    tracks = result["tracks"]
    name = result.get("name") or sid
    for w in result.get("warnings", []):
        log.warning(f"  [LinkSync] {w}")
    log.info(f"  [LinkSync] resolved {len(tracks)} track(s) for {kind} '{name}' via {source}")

    if not tracks:
        log.warning("  [LinkSync] nothing to sync (0 tracks resolved)")
        return 0

    # ponytail: only the scrape fallback can hand us album="" (spotipy
    # always has a real album). Default to the track's own title so the
    # folder-name pattern downloader.py uses everywhere (`f"{artist} -
    # {album}"`) doesn't produce a broken "Artist - " folder -- confirmed
    # against a real playlist during Task 43's smoke test, not theoretical.
    for t in tracks:
        if not t.get("album"):
            t["album"] = t["title"]
            t["album_artist"] = t["artist"]

    if dry_run:
        resolved = _resolve_to_device(tracks)
        n_present = sum(1 for r in resolved if r.get("device"))
        for t, r in list(zip(tracks, resolved))[:40]:
            tag = "RETAG (already on device)" if r.get("device") else "DOWNLOAD"
            print(f"  {t['track_number']:>3}  {t['artist']} - {t['title']}  [{t['album']}]  -> {tag}")
        if len(tracks) > 40:
            print(f"  ... ({len(tracks)} total)")
        print(f"[DRY-RUN] {n_present} already on device (would retag in place), "
              f"{len(tracks) - n_present} would be downloaded+transferred, source={source}")
        if kind == "playlist":
            print(f"[DRY-RUN] would also write {wpi._sanitize(name)}.m3u8 after transfer")
        return 0

    try:
        for t in tracks:
            t.setdefault("track_id", t["id"])
        meta = gc.enrich_metadata(tracks)
        for t in tracks:
            hit = meta.get(t["id"], {})
            t["genre"] = hit.get("genre", "Unknown")
            t["release_year"] = hit.get("year") or t.get("spotify_year", "")
    except Exception as e:
        log.warning(f"  [LinkSync] genre enrichment failed ({e}) -- tracks will land as 'Unknown' genre")

    # Song-by-song device check -- a track already present is invisible to
    # downloader.run_downloads() (its own has_track() check silently skips
    # it, tagging included). Retag it directly here instead of leaving it
    # with whatever (possibly stale/blank-genre) tags it already had; only
    # hand the genuinely-missing tracks to run_downloads().
    resolved = _resolve_to_device(tracks)
    to_download, n_retagged, n_retag_failed = [], 0, 0
    for t, r in zip(tracks, resolved):
        device_ref = r.get("device")
        if not device_ref:
            to_download.append(t)
            continue
        log.info(f"  [LinkSync] already on device, retagging: {t['artist']} - {t['title']}")
        if _retag_existing_on_device(device_ref, t):
            n_retagged += 1
        else:
            n_retag_failed += 1
    if n_retagged or n_retag_failed:
        log.info(f"  [LinkSync] retagged {n_retagged} already-present track(s) in place "
                 f"({n_retag_failed} failed)")

    stats = {"downloaded": 0, "failed": 0, "albums": 0, "transfer_ok": 0, "transfer_fail": 0}
    if to_download:
        track_map = {f"__link_{kind}_{sid}__": to_download}
        cancelled: list = [False]
        stats = downloader.run_downloads(track_map, cancelled, liked_album_ids=set(), sp_client=None)
    log.info(f"  [LinkSync] download stage done: {stats}  (+{n_retagged} retagged in place)")
    if format_target.current() != "best":
        if len(tracks) > len(to_download):
            log.info(f"  [Format] {len(tracks) - len(to_download)} track(s) already on the device "
                     f"were left in their current format")
        for t_title, wanted, got in format_target.REPORT:
            log.info(f"  [Format] {t_title}: requested {wanted}, delivered {got}")

    if kind == "playlist":
        _write_playlist_m3u8(name, tracks, storage)

    return 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="Spotify track/album/playlist link or URI")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force-fallback", action="store_true",
                     help="skip spotipy, use the no-developer-API scrape fallback directly")
    ap.add_argument("--storage", default="SD card")
    ap.add_argument("--format", default="best", choices=list(format_target.FORMATS))
    ap.add_argument("--on-miss", default="keep", choices=["keep", "skip"],
                    help="if a track isn't available in --format: keep the best result, or skip it")
    args = ap.parse_args()
    config.DOWNLOAD_TARGET_FORMAT = args.format
    config.DOWNLOAD_ON_MISS = args.on_miss
    if args.format != "best":
        log.info(f"  [Format] requested {format_target.FORMATS[args.format]}, "
                 f"Qobuz {'ready' if format_target.qobuz_ready() else 'has no login'}")
    return sync_link(args.url, dry_run=args.dry_run, force_fallback=args.force_fallback,
                      storage=args.storage)


if __name__ == "__main__":
    sys.exit(main())
