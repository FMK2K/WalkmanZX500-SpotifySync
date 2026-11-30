# Better Than Both — plan to close our flaws and gaps

**Status:** Phases 0 to 6 done (2026-11-29). Open items: GUI startup over target (Phase 3), the skin's
on-screen check and the Sony rescan of a tag edit (both need the user at the Walkman).

**Basis:** `docs/planning/walkman_studio_comparison.md` (2026-11-29).

**Goal:** keep what only we have (automated sourcing, curation at scale, device-verified safety, the on-device
skin) and add what only Walkman Studio has (hands-on control, a browsable library, polish). Cut our own excess
along the way rather than piling more on top of it.

**Ground rules**
- Build on existing modules first and write as little new code as possible.
- Anything that writes to the device goes through the existing guarded paths (`mk39_tag_write_gate`, the
  `adb_transfer` safe-overwrite, the `.deleted` quarantine). No new delete paths.
- Reads come from cached data. The device is only touched on an explicit click, because concurrent sessions may be
  using it.
- Success means no new test failures against a fresh baseline. The suite is not green today.

---

## Phase 0 — Land what's already built (gating)

**Update 2026-11-29:** the Task 49 GUI work (Studio shell, format picker, library pages, player/lyrics/trim/backup)
was committed with the skin work in a single snapshot commit (`c53a138`), which is now GitHub `main`. The old
`master` was renamed `legacy-gui` (the older GUI version); the old upload on `main` is kept as `main-old-upload`.
So `main` currently holds untested work.

- [x] ~~Split the work into commits~~. Done as one snapshot instead. Split it later only if a revert needs to isolate
      the skin change (`CassetteView.java`).
- [x] Run the full test suite against a fresh baseline and record any new failures. **Done 2026-11-29: 0 new
      failures** (main 810 passed / 648 failed / 28 errors vs. pre-snapshot `7d06170` 795 / 648 / 28; the +15 are
      the new tests). The 648 + 28 pre-existing failures feed Phase 1. Details in `progress.md`.
  - Fixed on the way: `test_canary_tag_roundtrip_retry.py` reached the real device over MTP at import and hung
    the whole suite (pre-existing). Now mocked.
- [x] Click through every page in the live GUI. **Done: all 19 pages open with 0 errors, startup 4.7 s, 142 labels;
      none of the 112 baseline labels is missing** (`tests/gui_button_baseline.json`; the comparison's "88" counted
      tool buttons only).
- **Done when:** the test comparison is recorded and no button is lost. **PHASE 0 DONE (2026-11-29).**
- **Incident during Phase 0:** the real `state/` was wiped, then fully recovered the same day from a Windows
  shadow copy (see `progress.md`). Nothing was lost; a zip backup is in `archive/state_backups/`.

## Phase 1 — Pay down our own debt (the flaw no feature will fix)

**PHASE 1 DONE (2026-11-29).** Details in `docs/planning/phase1_audit.md`.
- Code: about -6,900 src lines (tier A -3,408, tier B -2,998, dead auditor prune -75, dead `wpd_transfer` deletes -404).
- One guarded delete path, `device_delete`, for ADB deletes; the remaining exceptions are listed with reasons.
- LibraryAuditor folder passes gated off; FULL PIPELINE asks first and refuses under Dry-run.
- Transfers verified by size + SHA-256 on the storage actually written (fixes internal-storage checks).
- Tests: no newly failing tests across every step.
- **Carried into Phase 2:** a 5-minute on-device check of `device_delete` (one soft delete into `.deleted/`) and of
  transfer verification on both storages. The Walkman was not connected at wrap-up.

- [ ] Run `/ponytail-audit` over the safety layers (`mk34_*` to `mk39_*`, `mk15_*`, ~10k lines). List each one as
      **keep** (it guards a real delete or write path), **merge**, or **delete** (never called, or duplicates another).
- [ ] Map every destructive primitive to one guarded path (`mutation_path_audit.py` already does discovery; re-run it).
- [ ] Delete or isolate the dormant, unsafe `LibraryAuditor` paths (memory: `project_library_auditor_dormant_unsafe`).
- **Decided (2026-11-29): no audit.** The user accepts the risk that past deep-clean deletions (before the
  2026-11-01 dedup-guard fix) removed some alternate recordings.
- **Done when:** the module count and line count go down, every delete path has one guard, and the tests show no
  new failures.

## Phase 2 — Real library data (fixes the fake Hi-Res page)

**PHASE 2 DONE (2026-11-29).**
- Extended `walkman_tag_scan.py` (no new scanner): it also reads codec, bit depth, sample rate, bitrate
  and art presence from each 512 KB head. FLAC STREAMINFO and PICTURE blocks are parsed by hand, because
  mutagen refuses a head where the cover runs past the cut. Results go to a new `media_info` table in
  the `sync_state` DB. Fixed on the way: the scanner read `src/walkman_snapshot.json` since the September
  reorg, so it had never run since then.
- Incremental: `walkman_tree_gen` now also records `_size` + `date_modified` from MediaStore; a file is
  re-read only when either changes.
- Timing (200 files): 0.06 s per file at 512 KB, 0.04 s at 64 KB (64 KB cuts covers off, so 512 KB stays).
  Full first scan of 11,701 files: about 11 minutes. Unchanged rescan: 0 files, under a second.
- Result: quality known for 11,689 of 11,701 tracks. **1,419 Hi-Res FLACs** (887 at 24/44.1, 339 at 24/48,
  25 at 24/88.2, 166 at 24/96, 2 at 24/192); 2,161 FLACs are 16/44.1. Spot check of 4 random files against a
  full-file read: 4/4 match.
- GUI: "Lossless" page replaced by **Hi-Res** (lossless and over 16-bit or over 48 kHz), Format column
  shows quality (`FLAC 24/96`, `MP3 320k`), search filters on it, "Scan quality" button.

- [ ] Add codec, bit depth, sample rate, bitrate and art-present to the device snapshot.
  - The cheap route: pull only the first ~64 KB of each file (header plus tags) and parse it with mutagen on the PC.
  - Time it on 200 files before committing to the full 11,841.
- [ ] Store the result in SQLite, extending the existing `sync_state.py` database rather than adding a new one.
  `library_index.py` reads from it.
- [ ] Make the scan incremental: re-read only files whose size or modified time changed (the `ls -lR` scan from
      Task 35 already provides both).
- [ ] Replace the "Lossless" page with a true **Hi-Res page** (over 16-bit or over 48 kHz), plus format/quality
      filters.
- **Done when:** a rescan of an unchanged library takes minutes, not hours, and the Hi-Res page counts match spot
  checks.

## Phase 3 — A library people browse, not a console

**PHASE 3 DONE (2026-11-29), one target missed.**
- Album grid: covers cached by the same header scan (`state/thumbs/`, one 160 px JPEG per album folder;
  3,360 covers, 507 folders without art). Only the tiles in view are drawn.
- Artists: double-click opens their albums. Global search box in the sidebar (artists, albums, songs).
- Inspector: tags, quality, storage, cover-art status, favorite + playlists (from the favorites/playlists
  plan), and the Walkman Skin cassette colour for the album.
- Library mode (default, 9 pages) and Operator mode (all 20), remembered in `state/gui_prefs.json`.
- Startup: the tool panel is now built just after the first paint. Measured today: last commit 9-10 s,
  now about 7.6 s to first paint. **Target (under 3 s) not met**; the rest is CustomTkinter drawing its
  rounded widgets. Next step if it matters: plain tk widgets in the dock and Overview.
- Browsing never touches the device. Screenshot pass of every page: 0 errors.

- [ ] **Album grid:** thumbnails pulled from the embedded art during the Phase 2 header read and cached in
      `state/thumbs/`. Lazy-load them and keep the GUI responsive.
- [ ] **Artist view** with drill-down to albums. **Global search** across songs, albums and artists.
- [ ] **Inspector panel** for the selected track or album: tags, format and quality, storage location (internal or
      SD), and **which playlists it's in plus its favorite status**. Neither app shows playlist membership today.
- [ ] **Two modes:** a **Library** mode that is the default and focused on browsing, and an **Operator** mode that
      keeps today's tool pages and the log dock.
- [ ] **Faster startup:** build pages on first visit, not at launch (target under 3 s, ~10 s today).
- **Done when:** browsing never touches the device, and a screenshot pass of every page has been reviewed.

## Phase 4 — Hands-on control (their biggest advantage)

**PHASE 4 DONE (2026-11-29).** `src/tag_edit.py`, `src/plan_edit.py`, dialogs in `main.py`.
- Tag sheet (track or album): only changed fields are written; genre fill-only unless "Overwrite existing
  genre" is ticked; renumber 1..N; cover by file pick (drag-and-drop skipped: Tk has no native DnD).
  Each file: pull to temp, edit, `copy_file_to_device(overwrite=True)` (sidecar push + verify + swap),
  then size + SHA-256 check. MP3 stays ID3 v2.3; covers go through `cover_art` (baseline JPEG).
- Lookup picker: Deezer + MusicBrainz/Cover Art Archive candidates; nothing applies until picked.
- Playlist editor over the favorites/playlists plan: add, reorder, to top, remove, remove repeats,
  save (+ .bak), send as .m3u8 through the existing import path.
- Favorites: queue/unqueue in the plan; the favorites run stars it. It never un-stars (the star is a
  toggle the tool only turns on), so unqueue says so.
- Device round trip on a generated test file in a test folder: edit verified by SHA-256, test file deleted.
  Not done: the Sony app's own "Update database" rescan (the user does that on the Walkman).

- [ ] **Tag sheet** for one song or a whole album: edit title, artist, album, album artist, track/disc, year and
      genre; renumber; replace the cover by drag-and-drop or file pick. Writes go through `mk39_tag_write_gate` and
      the device push uses the `adb_transfer` safe-overwrite.
  - **Decided (2026-11-29):** the tag sheet has an "overwrite existing genre" option that is **off by default**, so
    manual edits behave like the automated fill-only rule unless the user ticks it. Automated passes stay fill-only
    with no option.
- [ ] **Lookup picker:** candidates from MusicBrainz/Cover Art Archive and Deezer. The clients already exist in
      `genre_client.py` and `walkman_cover_fill.py`. Nothing is applied automatically; the user picks.
- [ ] **Playlist editor:** open an `.m3u8`, add from the library, reorder, move to top, remove repeats, then save
      through the existing `walkman_playlist_import` path. Covers Spotify-generated and hand-made playlists alike.
- [ ] **Favorites toggle** from the inspector, queued into the existing `walkman_favplaylist_apply` plan. The star is
      a toggle, so the existing pre-check is kept.
- **Done when:** a single-track edit round-trips (edit, push, the Sony app rescan shows it) on one test album.

## Phase 5 — Small parity items (only the ones that earn their place)

**PHASE 5 DONE (2026-11-29).**
- Lyrics: Lyrics.ovh (plain text) after an LRCLIB miss; timing offset in the lyrics window (remembered)
  and `config.LYRICS_OFFSET_MS` for pipeline-written .lrc files.
- Backup: `--only "<artist or album>"` for backup and restore; restore checks free space (200 MB
  headroom) per storage and pushes nothing there if short.
- Push presets: already covered: Link Sync's "MP3 320 kbps" format encodes lossless down. No new code.
  Found: that encode uses `-vn`, which drops the embedded cover (the cover-fill stage puts one back later).
- Trim: "Preview the cut first?" plays just that span (`device_media.play(path, start, end)`).

- [ ] **Lyrics:** add Lyrics.ovh as a fallback after LRCLIB, plus a global timing offset (+/- ms) for synced lyrics
      that start early or late.
- [ ] **Backup:** add per-album and per-artist scope. Space check before restoring.
- [ ] **Push presets:** when sending to the device, offer "bit-perfect" or "down-convert to save space" (FLAC to MP3
      320). This links to `storage_thresholds`. Down-convert only, never lossy to FLAC.
- [ ] **Trim:** keep the current start/end dialog and add a preview-the-cut button through `device_media.play`.
  - No waveform studio (YAGNI for a curation tool). Revisit if trimming becomes frequent.

- [ ] **Hi-res source (decided 2026-11-29: keep the Hi-Res FLAC option, research free alternatives).** Research
      findings are below. Next step: a cheap overlap test, not a new downloader.
  - **Free and legal hi-res exists, but only for niche catalogs:**
    - Bandcamp free / $0 name-your-price releases. FLAC at whatever bit depth the artist uploaded; 200 free
      downloads per month per account; no official API, only community scrapers (`free-bandcamp-downloader`).
    - Internet Archive (Live Music Archive, public-domain and Creative Commons uploads). Has a real search API.
    - Label samplers: 2L (24/96 to 24/192), Linn free-download promotions, HDtracks sampler, Blue Coast. Single tracks,
      not albums.
  - **None of these cover a mainstream, Spotify-sourced library.** For that catalog, hi-res means Qobuz or Tidal
    (both up to 24/192; streamrip already supports both). Both are paid, and downloading through streamrip may break
    their terms of service.
  - **Overlap test, done 2026-11-29** (100 albums; details in `findings.md`): only **1 of 100** albums is free,
    legal and the real release on Bandcamp, with bit depth unknown. Every Internet Archive match was an unlicensed
    upload. **Decision: no free hi-res resolver, and the project stays free-only, so paid sources are parked.**
    Keep the Hi-Res FLAC option and the honest "delivered: 16-bit" labelling. If free-only is ever relaxed, the
    route is a Tidal/Qobuz account through the existing streamrip path (gbrain page
    `decisions/hires-flac-source-free-only`).
  - **Side finding:** about 18 of 100 albums are sold as FLAC on the artist's or label's official Bandcamp page.
    A "buy on Bandcamp" link in the inspector (Phase 3) would cost almost nothing, if wanted.

## Phase 6 — The part neither has: close the loop on the device

**PHASE 6 DONE in code (2026-11-29); on-screen check pending (the Walkman is PIN-locked).**
- M3: the skin keeps its own clock (Sony reports position 0), the tape winds left to right, reels spin at
  constant tape speed, pause eases to a stop. M4: prev / play-pause / next (hidden if the session lacks
  the action), volume slider, HR badge, favorite star, playlist line, spin-only without a duration.
  M5: shell colour crossfade, sweeping sheen while playing, seeded glitter (~1 in 7 albums), tilt parallax.
- PC side: `walkman_skin_index.py` pushes quality/favorite/playlists for 11,154 tracks to the app's own
  files folder (no storage permission needed). The PC inspector shows the same shell colour and opacity
  (`library_index.cassette_identity`, a port of Java's `String.hashCode` + `Random`).
- Built, installed, launched: process runs, no crash in logcat. Not yet seen on screen.

**Runs alongside Phases 2 to 4** (decided 2026-11-29). The skin is Android code in `android/walkman_skin/` and shares
nothing with the Python GUI work except the album-colour seed below, so the two tracks don't block each other.

- [ ] Finish companion app milestones M3 to M5 (spinning reels, tape winding from the real playback position,
      transport, crossfades). Plan: `zx507_companion_app_plan.md`.
- [ ] **One identity across PC and device:** the PC inspector and the skin show the same album colour and
      per-album translucency, computed from the same cover with the same seed.
- [ ] **Optional:** show playlist and favorite status for the playing track in the skin. The data has to come from
      PC-generated state pushed to the device, because the Sony session doesn't expose it.

## Out of scope (decided, with reasons)

| Item | Why not |
|---|---|
| SenseMe 12-Tone | Targets classic Sony players and their local player; no effect on an Android Walkman. Needs librosa. |
| macOS port / multi-device support | Single user, single ZX507. Revisit only if this is shared. |
| Waveform studio, channel routing | Editing tools, not curation; low use. |
| Backup encryption | Local backup folder, single user. A zip-and-encrypt step can be added later if backups leave the machine. |
| `folder.jpg` writing | Verified that the Sony player ignores it; it shows embedded art only. |
| DMG-style packaging and an updater | Maybe a PyInstaller `.exe` after Phase 3, if the user wants to share the app. |

## Decisions (answered 2026-11-29)

1. Past deep-clean deletions: **accept the risk**, no audit.
2. Manual genre edits: **an overwrite option, off by default**. Automated passes stay fill-only.
3. Phase 6 (the skin): **alongside** Phases 2 to 4.
4. Hi-res source: **keep the option**, research free alternatives (findings in Phase 5).

## Risks

- The Phase 2 header read over ADB may be slow at 11,841 files. The 200-file timing test decides whether it's worth
  doing.
- Phase 1 deletions could remove a guard that is actually needed. Each delete needs a caller check and a test run.
- Device contention with concurrent sessions: Phase 2 scans and Phase 4 pushes run only on an explicit click, after
  checking with the user.
