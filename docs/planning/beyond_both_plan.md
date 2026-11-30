# Better Than Both — plan to close our flaws and gaps

**Status:** Phase 0 done (2026-11-29). Phases 1 to 6 are drafts; each stays plan-only until it is approved.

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
