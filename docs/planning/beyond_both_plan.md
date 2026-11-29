# Better Than Both — plan to close our flaws and gaps

**Status:** DRAFT, not signed off. No code written. Every phase stays plan-only until it is approved.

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

The Task 49 GUI work (Studio shell, format picker, library pages, player/lyrics/trim/backup) sits uncommitted on this
branch, mixed in with the skin work.

- [ ] Split the work into commits: GUI/Task 49 on its own branch, Android skin on `feature/hifi-silver-skin`.
- [ ] Run the full test suite against a fresh baseline and record any new failures.
- [ ] Click through every page in the live GUI. `tests/test_gui_buttons.py` must still find all 112 labels.
- **Done when:** both branches are committed, the test comparison is recorded, and no button is lost.

## Phase 1 — Pay down our own debt (the flaw no feature will fix)

- [ ] Run `/ponytail-audit` over the safety layers (`mk34_*` to `mk39_*`, `mk15_*`, ~10k lines). List each one as
      **keep** (it guards a real delete or write path), **merge**, or **delete** (never called, or duplicates another).
- [ ] Map every destructive primitive to one guarded path (`mutation_path_audit.py` already does discovery; re-run it).
- [ ] Delete or isolate the dormant, unsafe `LibraryAuditor` paths (memory: `project_library_auditor_dormant_unsafe`).
- [ ] **Open item, the user decides:** audit past deep-clean deletions for lost alternate recordings, since the
      dedup guard never worked before 2026-11-01. Needs the journals in `state/` and the backup.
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
  - **User decision:** a manual edit is an explicit choice, so it may overwrite an existing genre. The fill-only
    rule stays in force for automated passes.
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

## Phase 6 — The part neither has: close the loop on the device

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

## Decisions needed from the user

1. Phase 1: audit past deep-clean deletions now, or accept the risk?
2. Phase 4: may manual tag edits overwrite existing genres? (Proposed: yes for manual edits, fill-only for automated
   passes.)
3. Phase order: is Phase 6 (the skin) to run alongside Phases 2 to 4, or after them?
4. Hi-res source: retry the Qobuz login, or drop the Hi-Res FLAC download option until a source works?

## Risks

- The Phase 2 header read over ADB may be slow at 11,841 files. The 200-file timing test decides whether it's worth
  doing.
- Phase 1 deletions could remove a guard that is actually needed. Each delete needs a caller check and a test run.
- Device contention with concurrent sessions: Phase 2 scans and Phase 4 pushes run only on an explicit click, after
  checking with the user.
