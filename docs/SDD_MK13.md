# SDD — MK13: The Library Curation Era

**System:** SpotifyTunerMK12 codebase (`C:\Users\FeisalK\WalkmanZX500 SpotifySync\SpotifyTunerMK12`), Sony Walkman NW-ZX507 sync platform.
**Document version:** 1.1 (2026-09-09)  ·  authoritative `.docx` build: `SDD_MK13.docx` (rebuilt via `docs/md_to_docx.py`)
**Builds on:** `SDD_MK12.md` (MK11/MK12 Operational Hardening) and, below it, `SDD_MK37_MK37_1_MK37_2.md` (the semantic-integrity mediator). Neither is restated.
**Iterations covered:** one continuous multi-day session, 2026-08-29 → 2026-09-06 — from "downloads mostly land" to "followed-artist catalogs are substantially complete, favorites and playlists are real, cover art shows, and it runs from one GUI button." **v1.1 (2026-09-09)** adds §10 — a feature-gap register reconciling what `README.md` describes against what is actually wired in `src/`.
**Companion artifacts:** `task_plan.md` / `progress.md` (cont.27–46) / `findings.md` — the planning-with-files record, the primary source for this doc. `README.md` Part IX — the narrative version. `catalog_completeness.html` — the per-artist album audit (also an Artifact). Memory `project_walkman_hires_player_playlists_favorites.md` updates #4–#12 — the cross-session record of the Playlists/Favorites solution.

---

## 0. SDD lineage — the route to here

The full chain of design docs is in `docs/sdd_history/` (extracted from the archived project snapshots in `C:\Users\FeisalK\WalkmanZX500 SpotifySync\`). Read in order they are the route a future dev takes to understand how the codebase reached its current shape:

| Doc | Era | What it covers |
|---|---|---|
| `SDD_SpotifyTunerMK4_Rev14.docx` | MK3–MK4 | first Spotify→Walkman sync; transfer basics |
| `walkman_sdd_rev6_complete.docx` … `walkman_sdd_rev12.docx` | rev6–rev12 (MK5–MK7) | MTP transfer, genre APIs, folder layout |
| `walkman_sdd_MK6.0.docx` … `walkman_sdd_MK6.9.docx` | MK6 point releases (MK8) | patch-driven hardening of the MK6 core |
| `walkman_sdd_MK8.docx` | MK8 | consolidation |
| `walkman_sdd_MK15.docx`, `MK16`, `MK18`–`MK22` | MK15–MK22 (MK10–MK11) | the CTO maturity arc — README Part II (MK26–MK33) is this line renumbered |
| `SDD_MK37_MK37_1_MK37_2.md` | MK37–MK39.1 (MK11) | the semantic-integrity mediator: `mk37_wiring.py`, the mutagen write gate, the MK38.0 freeze |
| `SDD_MK12.md` | MK11 / MK12 | Operational Hardening: MTP/COM/ADB transport resilience, subprocess isolation, `preflight` wiring |
| **`SDD_MK13.docx`** (this doc) | MK13 (MK12) | **The Library Curation Era** |

**No SDD past this one.** README Part X (Curation Hardening + Full GUI Exposure, 2026-09-06→08) and Part XI (`src/` reorg + git, 2026-09-08) are narrative-only — this document plus `README.md` Parts IX–XI and `task_plan.md`/`progress.md` (cont.46→52) are the current design record. §10 below is the reconciliation between the README and the wired code as of 2026-09-09.

Nothing in MK13 changes the MK37→MK12 stack. It adds standalone curation scripts beside the pipeline and a thin orchestrator seam (`SpiralOrchestrator._run_tool`).

---

## 1. Executive summary

MK12 closed with the transport layer contained but the *library* — the ~8,000 files on the card — in poor shape: ~2,600 albums split across two or three folders, ~40–50 % of files with no embedded cover art, thousands of within-album duplicates, hundreds of mislabeled downloads, and a native-player Playlists/Favorites tab no PC-side process could write to.

MK13 fixed the library. The through-line: **the Sony HiRes player keys every piece of state — `is_favorites`, `playlist_tracks`, embedded cover art — to a specific on-device file at a specific path, and there is no root and no exported ContentProvider.** So every fix is either a file the player will re-scan, or a UI tap.

Five bodies of work:

1. **Playlists & Favorites, without root.** Playlists via `.m3u8` import (the scanner *does* import a well-formed one; a months-old `write_text_file_to_device` bug had produced malformed ones). Favorites via a UI-tap loop with a fuzzy matcher hardened against a real wrong-artist bug.
2. **The audit incident and the four-site pin.** A canonical-path consolidation pass moved ~900 favorited/playlisted files, orphaning their DB rows and every M3U8 that referenced them — because only 1 of `audit.py`'s 4 move paths honored the favorited/playlisted pin. All 4 now do, plus a `Music/Music/` nested-path guard.
3. **Structural cleanup — standalone tools** (§5): de-splinter, deluxe-merge, fav-upgrade, cover-fill, year-backfill, storage-rebalance, and a read-only 5-axis incompleteness audit.
4. **The fill tools** — `catalog_fill_scoped.py` (absent *and* partial), `mislabel_redownload.py`, `walkman_cover_fill.py`.
5. **GUI integration** — a `curate` spiral mode + `🧹 CURATE LIBRARY` button running the whole chain; the `covers` stage additionally on every device-touching mode.

**Structural findings — the takeaways of this era:**

1. **State keyed to a file path needs the pin at EVERY move site.** `audit.py` had 4 move paths and the pin at 1. The incident was a *coverage* bug, not a logic bug — same class as MK12's "recovery code that exists but isn't wired into the failing path."
2. **Favorites survive a full DB rebuild; playlists do not.** The player re-matches `is_favorites` by content/tags, so a *moved* favorited file keeps its star — only a *deleted* one loses it. Playlists (`.m3u8`, relative paths) break on any move and are regenerated every run.
3. **At library scale, exact-normalized title matching is wrong ~15–30 %, one-directionally — it inflates "missing."** Retagged titles, dropped feat credits, edition suffixes, split folders. This would have had the fill tools re-download present tracks. The fix (§6) is a fuzzy layer over a *flat, folder-unioning* album index — routing through `DeviceLibrary._find_best_entry` **regressed** the numbers because it picks one folder and a split album has several.

**Status at close (2026-09-06):** Playlists and favorites recovered and verified in-app. Three dedup passes + de-splinter + deluxe-merge run live (~980 duplicates removed, 814 files consolidated, 59 pairs merged). A scoped 459-track catalog-fill of absent albums landed; the full absent-*and*-partial fill (~3,400 tracks) is built and dry-tested but not run. `curate` mode is dry-tested end-to-end (10 stages, 758 s, exit 0). Cover-fill is validated on one album and wired into every mode. Open items in §8.

---

## 2. Architecture

MK13 adds **no new layer**. It adds standalone curation scripts *beside* the pipeline, plus one orchestrator seam:

```
GUI button  ─▶  cli_runner.py <mode>  ─▶  SpiralOrchestrator.run()
                                             │  Rev 1–3 (existing: dedup/download/tag/audit)
                                             ▼  post-revolution:
        _run_tool("...", script)  ─▶  subprocess: python <script> [--execute | --dry-run]
             catalog_fill_scoped · mislabel_redownload · walkman_desplinter
             walkman_deluxe_merge · walkman_fav_upgrade · walkman_cover_fill
             + cli_runner {artist-completeness-report, scan-duplicates, build-favorites-playlists-plan}
             + walkman_playlist_import
                                             ▼
                        adb_transfer.py / mtp_transfer.py  (unchanged transport)
                                             ▼
                                      Sony NW-ZX507
```

**Why subprocess** (same reason as MK12's `GUI_SUBPROCESS_PIPELINE`): each tool does a full device scan + thousands of ADB round-trips; running them in the long-lived orchestrator compounds handle/COM leakage. `_run_tool` streams the child's stdout into the log pane, honors `self._dry_run` (append `--execute` on real runs, `--dry-run` where supported, else the script's own dry default) and `self._cancel`.

**The favorited/playlisted pin, as a cross-cutting concern.** Every tool that deletes or moves a file loads `walkman_dedup._load_favplaylist_protected_paths()` (mtime-cached; reads `favorites_playlists_plan.json`) and skips any path in it. Enforced in: `audit.py` (4 sites), `walkman_dedup.py` deep-clean, `cli_runner.py` deep-clean `--from-log`, and each of the 6 new tools. Cover-fill is exempt — it rewrites a file *in place* at the same path.

---

## 3. Playlists & Favorites — the no-root solution

### 3.1 The constraint

`com.sony.walkman.highresmediaplayer` keeps its own SQLite `media.db` behind a **non-exported** `PlayerMediaProvider`. `is_favorites` is a column on `tracks`; playlists are a `playlists` table + a `playlist_tracks` junction. No root (`su` absent), app not debuggable (`run-as` refused), direct DB read denied. The only PC-side levers: drop a file the scanner picks up, or simulate a UI tap.

### 3.2 Playlists — `.m3u8` import

`MediaScannerService` **does** import a well-formed `.m3u8` on a normal rescan. It never found one because `adb_transfer.write_text_file_to_device` had a contract mismatch with `copy_file_to_device` (REV 14.8: "`dest_parts` is a folder; filename from `src.name`") — it had been silently creating a *directory* `<playlist>.m3u8/` with a random-named tempfile inside, since at least 2026-04-30.

- **Fix:** write to a proper local temp file named `filename`, then `copy_file_to_device(tmp, dest_parts, …)`.
- **`walkman_playlist_import.py`:** reads `favorites_playlists_plan.json`, writes one `<sanitized name>.m3u8` per playlist to `Music/` on the SD card; each line is `<parts[1:]>/<filename>` (drop the leading `Music`), relative to the m3u8's location.
- **Recipe:** regenerate the plan → run the import → trigger one "Update database" rescan. Idempotent. All 33 import with exact track-count match.

### 3.3 Favorites — `walkman_favplaylist_apply.py` (UI automation)

`adb shell input tap` + `uiautomator dump`, no root. Per track: type the title (minus any `(feat. …)` suffix) into the Library-top search box → tap the "song titles" count-chip at (120, 340) → dump the rows → match against the plan's `(artist, title)` → tap the row → the star toggle is a **fixed tap at (648, 848)** on the Now-Playing screen (no accessibility tree — screenshot + fixed coords is the only option).

Bugs hit and fixed: `uiautomator dump` fails ~⅓ of calls and leaves a stale file (rm the remote path first, retry on "dumped to"); `subprocess.run(env={"MSYS_NO_PATHCONV": "1"})` replaces the whole environment and breaks `adb` (must be `{**os.environ, …}`); **the star is a toggle** — a naive re-run un-favorites (check-before-tap + per-item state checkpointing); **a real wrong-artist bug** — `find_best_row`'s tier-3 fallback matched bare-title *substring* with no artist check and had starred 4 different-artist tracks (Steve Lacy "Only If" → Janet Jackson "If", etc.). Now strict: exact-normalized-title **and** artist-overlap.

### 3.4 The fuzzy re-star (MK13)

The strict matcher's precision-over-recall cost is a ~30–40 % NO-MATCH rate. MK13 added a **tier-2 fuzzy** to `find_best_row` (`_norm_fuzzy` strips parentheticals + trailing " - <edition>" tails; `_title_close` accepts exact / prefix within 3 chars / `SequenceMatcher ≥ 0.90` with a min-length guard) **plus multi-variant search queries** (full / punctuation-stripped / first-3 / first-2 words). **Artist overlap stays mandatory** — that is the load-bearing guard against §3.3 and is not relaxed. Recovered ~30 of 49 residual misses; the last ~19 are device search-index dead spots for short single-word titles ("Gbona", "500", "Wolves").

---

## 4. The audit incident

### 4.1 What happened

`cli_runner.py audit` runs, post-batch, four folder-restructuring passes. The batch phase's canonical-move code (`_canonical_dest_parts` → push to `Music/<Artist>/<Album>/`, delete original) already had a pin: *if this file's path is in `_load_favplaylist_protected_paths()`, force the destination back to the current path.* **The other three passes did not.**

An audit run moved ~900 non-pinned splinter files to canonical paths and pinned 224. That is correct *for those 224*. But `_consolidate_duplicate_folders` — which groups folders by their **last path component only** (so two different albums that share a title merge) and had no pin — then began collapsing the `Artist/Album/` structure the batch phase built and merging good folders *into* a pre-existing `Music/Music/` nested-bug tree (~1,668 folders). The ADB daemon also died mid-run. The pass was killed after 51 merges; its source-folder delete threw before running (calling `.Items()` on an ADB path string), so those 51 were file *copies*, not moves — **no data lost**. Playlist M3U8s and the `is_favorites` rows for the 900 batch-phase moves *were* invalidated, and were recovered by the §7 recipe.

### 4.2 The fix

`audit.py` applies the pin at **all four** move sites: batch Reorg (pre-existing); `_cleanup_all_mixed_folders` (was deleting protected dupes); `_consolidate_duplicate_folders` (skip a source folder if any file in it is protected; **never** pick a `Music/Music/…` path as canonical; skip a group where every candidate is nested there); the backtrack Reorg.

`_consolidate_duplicate_folders`'s folder-name-only grouping (still merges distinct same-titled albums by different artists) is a known residual — it is why `curate` uses `walkman_desplinter.py` (filename-keyed) for de-splintering instead of a full `audit`.

---

## 5. The curation tools

Standalone (`python <tool>.py`), dry-run by default, `--execute` to act, favorited/playlisted-pin-aware, resumable where they delete/move.

| Tool | Job | Method | Validated |
|---|---|---|---|
| `walkman_desplinter.py` | Collapse `Music/<Album>` + `Music/<Artist>/<Album>` + `Music/Music/<Album>` → one `Music/<Artist>/<Album>/`. | Group by `(norm_artist, norm_album)` from the **filename**. `adb mv` (instant, same-fs). Collisions left for dedup. Cross-storage skipped. | Live: 664 + 150 moves across two runs; 881 favs pinned. |
| `walkman_deluxe_merge.py` | Merge `Album` + `Album (Deluxe/Extended/Expanded)` pairs; renumber against the most-complete Deezer edition. | `album_completeness` Deezer fetch; dedup within (FLAC > MP3 > M4A); PIN protected. Unmatched titles keep their number. | Live: 59 groups; JID/*The Forever Story* verified. |
| `walkman_fav_upgrade.py` | Clear duplicate pairs in favorited/playlisted albums (plain dedup skips them). | For a pair whose delete-target is protected and keep-target is a real upgrade (FLAC-over-non-FLAC / `inferior_metadata`): **delete the inferior, no file moves**, queue star favorites (`fav_upgrade_restar.json`). | Live: 105 deletes, 89 re-star queued. |
| `catalog_fill_scoped.py` | Download tracks missing from a followed artist's albums — **absent and partial**. | `artist_completeness_report.json` + a per-track fuzzy device re-check; PARTIAL fills first, ABSENT only for deep artists (saved ≥ 2 or liked ≥ 15, expected ≥ 6); `--max-queue` cap; `--absent-only`. | Live: absent-only pass — 459/461 downloaded, 28 albums. Full pass (~3,400) dry-tested. |
| `mislabel_redownload.py` | Replace a wrong-content file (`mislabel_redownload_pending.json`). | Locate by `norm(artist+title)`; size-check the OVERSIZED bucket; delete (the downloader skips present tracks); re-feed all pending; verify + report "deleted but didn't come back". | Live: 11 deleted, 264 re-fetched; 1 unrecoverable (`Duckwrth – SOPRANO`). |
| `walkman_cover_fill.py` | Embed album art into files that have none (the player shows **embedded** art only). | One Deezer `cover_big` per album → `cover_art.normalize_bytes` → embed **in place** → push back. Records art-present files so repeat runs are cheap. | Live: "Denzel Curry – ii" — 6 covers, verified rendering after rescan. |
| `walkman_year_backfill.py` | Fill the release-year tag on files that have none (~30 % of the library). | One Deezer `/album` lookup per album for `release_date` → write the 4-digit year into `TDRC` / `date` **in place**. Resumable. | Dry-run validated. |
| `walkman_storage_rebalance.py` | Move whole album folders SD → internal toward a capacity-proportional music split (~99 %/1 % → ~82 %/18 %). | On-device `adb shell cp` across the mount boundary + size-verify + `rm` source (no PC round-trip); rollback on verify fail. Orders by fewest playlist tracks first (favorites survive a move; M3U8 lines don't — favsync regenerates them). | Dry-run: 309 folders / ~28 GB planned. |
| `walkman_incompleteness_scan.py` | Read-only 5-axis audit → `incompleteness_report.json` + `outputs/reports/incompleteness.html`. | cover/tag sample, catalog gaps, playlist gaps, folder splinters, storage split. | Run 2026-09-06 (§8 open-items table). |

---

## 6. The completeness matcher

### 6.1 The problem

`cli_runner.py artist-completeness-report` fetches each followed artist's Deezer discography + tracklists, then marks a track "missing" if it isn't on the device. The original check was `(norm_album, norm_title) ∈ dev_track_set`. At ~8,000 files that missed a large minority of real matches — and **every miss inflates `missing_count`**, which would have `catalog_fill_scoped` re-download present tracks.

### 6.2 Rejected

Routing through `device_library.DeviceLibrary.has_track` (album-folder-scoped). This **regressed**: `_find_best_entry` picks *one* folder by match score, and a split album (`Music/Because the Internet/` with 14 files + `Music/Childish Gambino/Because the Internet/` with 11) has several — a 19/19 album read as 6/19. Reverted; `contains_title` is unchanged.

### 6.3 Shipped

A **flat** `norm_album → {fuzzy_norm_title}` index that unions *every* folder mapping to an album name, matched with `device_library._fuzzy_title_in` (new helper: strip parentheticals + trailing " - <edition>"; accept exact / prefix within 3 / `SequenceMatcher ≥ 0.90` with a ≥ 5-char guard; the prefix rule also requires the shorter string be ≥ 4 chars or all-alpha so "500"/"5000" doesn't pass). Result: *Because the Internet* 19/19 (fixed), *Flower Boy* 14/14, ~75 "complete" albums (was ~50). Still undercounts heavily-split, heavily-retagged big albums (*Donda*, *Starboy*, *ASTROWORLD*) — the folder-split problem; `walkman_desplinter.py` is the lever.

### 6.4 The report

`catalog_completeness.html` (also an Artifact): 44 followed artists (30 deep), 455 studio albums — **80 complete / 180 partial / 195 absent**, ~4,245 missing tracks. **Broad but shallow** — core albums by top-followed artists sit at 20–60 % present.

---

## 7. The recovery recipe (repeatable)

After any pass that moves or deletes device files:

1. `python cli_runner.py build-favorites-playlists-plan` — re-resolve every Liked / playlist track to its current path.
2. `python walkman_playlist_import.py` — rewrite all 33 `.m3u8` files.
3. Trigger one "Update database" rescan (Library-top refresh icon at (558, 118) → YES at (585, 742)). ~5–8 min.
4. For **deleted**-file favorites only (moved ones keep their star — §1 finding 2): `WALKMAN_FAVPLAYLIST_PLAN=<queue>.json python walkman_favplaylist_apply.py favorites`.

Post-all-work this session: favorites 2,007 / 2,270 resolvable, playlists 2,850 / 3,214 — both up from the mid-incident 1,966 / 2,667.

---

## 8. Open items

| Item | State |
|---|---|
| Full catalog-fill (absent + partial, ~3,400 tracks) | Built, dry-tested, **not run**. Expect ~2–3 h + dedup churn. |
| `Duckwrth – SOPRANO` | Wrong-content file deleted; no provider had a clean copy. Manual source needed. |
| ~19 favorites re-star misses | Device search index returns nothing for short single-word titles. Root SQL or manual taps. |
| ~128 lossy-vs-lossy dupes in favorited albums | `fav_upgrade` only takes FLAC/metadata wins. |
| `_consolidate_duplicate_folders` folder-name grouping | Still merges distinct same-titled albums. Fix: folder-key = `(norm_artist, norm_album)` from file tags. |
| Long-title canonical filenames | ~24 push-fails + ~42 write-errors per audit run — path-length limit on very long `feat.` titles. Non-destructive. Fix: truncate or skip. |
| `walkman_reorganize.py` has NO favplaylist pin | `curate` avoids it; `reorganize` mode still calls it. Add the pin, or drop it in favour of desplinter + deluxe-merge. |
| Completeness matcher on split/retagged big albums | Undercounts. Mitigate: run `walkman_desplinter.py` before `artist-completeness-report`. |
| Cover art — 47% of files have none (~3,516) | `walkman_cover_fill.py` + the `covers` stage. Built, wired; not yet run library-wide (~1 h first pass). |
| Year tag — 30% missing (~2,213) | **Built** — `walkman_year_backfill.py` + the `year_backfill` stage. Not yet run library-wide. |
| Storage — music 98.8% SD / 1.2% internal | **Built** — `walkman_storage_rebalance.py` + the `storage_rebalance` stage. Dry-run: 309 folders / ~28 GB toward an 82/18 split. Not yet run. |

---

## 9. File-by-file change index (MK13 session)

**New:** `walkman_desplinter.py`, `walkman_deluxe_merge.py`, `walkman_fav_upgrade.py`, `catalog_fill_scoped.py`, `mislabel_redownload.py`, `walkman_cover_fill.py`, `walkman_year_backfill.py`, `walkman_storage_rebalance.py`, `walkman_incompleteness_scan.py`.

**Modified:**
- `audit.py` — favorited/playlisted pin at all 4 move sites; `Music/Music/` guard in `_consolidate_duplicate_folders`.
- `spiral_orchestrator.py` — `_STAGE_MATRIX`: new `curate` mode + tool-stages appended to `full`; `covers` + `year_backfill` on every device mode; `storage_rebalance` on `reorganize` / `curate` / `full` (before `favsync`). New `_run_tool()` subprocess helper. Post-revolution stage calls.
- `cli_runner.py` — `curate` in `MODES` + usage; `artist-completeness-report` rebuilt on a flat, folder-unioning fuzzy album index.
- `device_library.py` — new `_fuzzy_norm_title` / `_fuzzy_title_in` helpers (`contains_title` itself unchanged).
- `walkman_favplaylist_apply.py` — tier-2 fuzzy in `find_best_row` (artist-overlap still mandatory); multi-variant search queries; `WALKMAN_FAVPLAYLIST_PLAN` env override + separate state file.
- `walkman_dedup.py` — `_strip_feat` also strips `(with …)`; favplaylist-protection helpers + mtime cache.
- `adb_transfer.py` — `write_text_file_to_device` folder-not-file fix.
- `walkman_playlist_import.py` — `.m3u8` writer from the plan (built at the MK12/MK13 boundary).
- `main.py` — `🧹 CURATE LIBRARY` button, `_start_curate` / `_curate_thread`, button-state wiring, `FG_GREEN`.
- `config.py` — `PRIMARY_DOWNLOAD_PROVIDER = "streamrip"`, `DOWNLOAD_PROVIDERS["streamrip"] = True`.
- `~/AppData/Roaming/streamrip/config.toml` — Deezer ARL (credential; MP3-128 due to a streamrip 2.1.0 free-account bug).

---

## 10. Feature-gap register — README vs wired code (v1.1, 2026-09-09)

### 10.0 Purpose and how to read this section

`README.md` is the human-facing guide; this document is the design contract. Where
the two disagree, **this section is authoritative** and the README is the defect.

This section serves two roles:

1. **Contract of record** — §10.1 and the "Reality" column of §10.2 state, with
   file/line anchors, what the wired system *actually does* today. Treat these as
   the current system contract: any future change that contradicts them must
   update this section in the same commit.
2. **Remediation spec** — each gap G1–G7 has a target contract and, in §10.5,
   testable acceptance criteria. An agent picking up a gap implements against
   §10.5, not against a prose description elsewhere.

`README.md` has eleven Parts written across ~18 months. Parts I–VIII and the front
matter (§1–§14) describe the pre-spiral, pre-curation architecture and were never
retro-fitted. §10.1–§10.2 are the reconciliation: what the README tells a reader
they have, versus what `src/` actually runs. Verified against the live tree on
2026-09-09 (device reconnected: `NW-ZX500Series` on ADB).

### 10.1 The two orchestrators, and which button reaches which

| Button (`main.py`) | Thread | What actually runs |
|---|---|---|
| `▶ START SYNC` | `_sync_thread` | `config.SPIRAL_ENABLED` defaults **True** → `_spiral_run("full")` → `SpiralOrchestrator`. The legacy `WalkmanSyncAgent.run_sync()` waterfall in the same method is **unreachable** unless `SPIRAL_ENABLED=False`. |
| `⬇ DOWNLOAD ONLY` | `_download_thread` | `_spiral_run("download")` |
| `🔍 AUDIT ONLY` | `_audit_thread` | `_spiral_run("audit")` |
| `🔀 REORGANISE` | `_reorganize_thread` | `_spiral_run("reorganize")` |
| `🧹 CURATE LIBRARY` | `_curate_thread` | `_spiral_run("curate", dry_run=<Reorg-screen checkbox>)` |
| `⚡ FULL PIPELINE` | `_full_pipeline_thread` | The **only** path still calling `WalkmanSyncAgent.run_sync()` — the Stage 0–8 waterfall README §7 documents, wrapped in a 5-stage dedup/sync/reorg shell. |

`_STAGE_MATRIX` (`spiral_orchestrator.py:42`) drives the spiral. `"full"` = 19
stages (`dedup_hard, dedup_soft, completeness, download, transfer, tag, audit,
reorganize, catalog_scoped, duration_verify, mislabel_fix, desplinter,
deluxe_merge, fav_upgrade, covers, year_backfill, storage_rebalance,
album_normalize, favsync`) run across three genre-depth revolutions
(`_GENRE_DEPTH = {1:4, 2:7, 3:8}`).

### 10.2 Gap register

| # | README says | Reality | Status |
|---|---|---|---|
| **G1** | §6 "Buttons" table: 5 buttons (START SYNC, DOWNLOAD ONLY, AUDIT ONLY, REORGANISE, CANCEL). | `main.py` builds **~93 buttons**: the 6 core buttons + `⚡ FULL PIPELINE` + `🧹 CURATE LIBRARY` + ~80 `_tool_btn` entries in the Tools panel (genre-cache ops, log forensics, ADB/device diagnostics, LocalSend check, dedup + **every curation stage as a dry-run / EXECUTE pair**, promotion plan build/execute/rollback, genre-graph, completeness, snapshot viewers, batch-rebuild, config editors). | Doc lag. README §6 covers ~5% of the surface. Part X §88 ("Every Stage Is a GUI Button Now") is the closest current list; §6 itself is stale. |
| **G2** | §7 "What Actually Happens When You Press Sync — All 9 Stages" (Stage 0 Download → Stage 8 Audit). | That is the **legacy `WalkmanSyncAgent` waterfall**. `▶ START SYNC` runs `SpiralOrchestrator "full"` — different stage set, different names, different order, 3 revolutions. The 9-stage story is accurate only for `⚡ FULL PIPELINE` and the `SPIRAL_ENABLED=False` fallback. `run_sync()` calls inside `_audit_thread`/`_reorganize_thread`/`_sync_thread` are dead code by default. | Doc lag / architectural drift. Part IX §79 introduces `curate` but §7 was never rewritten for the spiral. |
| **G3** | §7 Stage 7: "the tool writes `.m3u8` playlist files … The Walkman's music player reads these to reconstruct your Spotify playlists." Reads as automatic + complete. | Two-part story. **(a) Fixed since the 2026-08-22 gap:** playlist + prioritized album-completeness, once legacy-only, were wired into the spiral on 2026-09-02 — `completeness` stage (Rev 1, `album_completeness.run_completeness_pass()`; `rank_followed_artists()` ranks by liked-track engagement) and `favsync` stage (`build-favorites-playlists-plan` → `walkman_playlist_import.py`). **(b) Still open:** `favsync` *writes* the M3U8s but cannot *load* them — it emits a WARNING telling the operator to manually trigger a device "Update database" rescan and to manually re-star deleted favorites via `walkman_favplaylist_apply.py favorites`. Smart / streaming-history playlists (legacy "Stage 7b" `smart_playlists()`) were **never ported** — only one M3U8 per Spotify playlist. | Partial. Prioritization gap **closed**; "playlists are automatic" and "smart playlists exist in the spiral" are **not** true. `MEMORY.md`'s "NOT fixed, real feature gap" line is now stale — should read "wired 2026-09-02; load step still manual." |
| **G4** | §9 "Method 0: LocalSend — WiFi Push (Optional, Internal Storage Only)" and §56 present it as a working optional transport. | **Broken.** The Walkman's LocalSend app now requires **mutual TLS (client certificate)**: `http://<ip>:53317/api/localsend/v2/info` returns raw TLS-Alert bytes, HTTPS gives `TLSV13_ALERT_CERTIFICATE_REQUIRED`. `localsend_transfer.py` speaks plain unauthenticated HTTP only. Every attempt fails → falls back to ADB/COM. `config.LOCALSEND_ENABLED` defaults `False`; the "Check LocalSend connection" button just reproduces the failure. | Root-caused 2026-08-22 (`task_plan.md:3021`), **not fixed** — needs client-cert generation + the LocalSend pairing/registration flow. README should mark it "currently non-functional." |
| **G5** | §6 implies `🔀 REORGANISE` is a safe "clean up folders" button. | `reorganize` mode runs `walkman_reorganize.reorganize_device()`, which has **no favorited/playlisted pin** (§8 open items). `curate` deliberately avoids the `reorganize` stage (uses `desplinter` + `deluxe_merge`); `reorganize` mode does not. A reorganize run breaks M3U8 playlist lines until its own `favsync` regenerates them, and loses the star on any file it deletes (favorites on *moved* files are content-rematched on rescan and survive). | Known residual. `walkman_reorganize.py` needs the pin, or `reorganize` mode should be re-pointed at the desplinter/deluxe-merge chain. |
| **G6** | §86 / §88 / Part XI §93 present the `curate` pipeline and per-stage buttons as ready. | Wired and compile-clean, but the full `curate` chain and `walkman_album_normalize.py --exhaustive` (the "IGOR still out of order" fix — scrambled TRCK tags in clean-looking folders) have **never been run end-to-end from the GUI** — the device was asleep/ADB-down at every session close through 2026-09-08. The 3 cleanup passes that did run used `--fix-tags`, not `--exhaustive`. | Unverified, not broken. **Unblocked 2026-09-09** — device reconnected. This is the live click-through README §93 lists as "Deferred". |
| **G7a** | §6 "Stats Bar … shows live counts" while running. | For spiral runs the bar reads **0/0/0 the entire run** — `_spiral_run` calls `orch.run()` as one blocking call and `_update_audit_stats()` fires once at the end. No progress-callback thread exists. | Known UX gap (`task_plan.md:3065`), not a bug. |
| **G7b** | §8 / §24 describe the genre graph as an active inference source. | 100 % of `.genre_cache.json` rows carry `source="phase1"`, which `_build_graph()` does not trust → `graph=off` every revolution → the starvation fallback (the genre-bleed mechanism from the 2026-09-02 investigation). Task 33 Part C (thread real provider identity through the Phase-1/1.5/2 waterfall) is deferred. | Partially mitigated by later diversity/specificity guards; root fix outstanding. |
| **G7c** | — | `audit.py._consolidate_duplicate_folders` groups folders by **last path component only**, so two different albums sharing a title merge (§4.2). This is why `curate` uses filename-keyed `walkman_desplinter.py` rather than a full `audit`. | Known residual (§8). |
| **G7d** | Prior findings flagged `adb_transfer.pick_storage_balanced()` as "built but never wired". | Still never called — but functionally **superseded** by `walkman_storage_rebalance.py` + the `storage_rebalance` stage (whole-folder SD↔internal rebalancing). | Cosmetic dead code, no longer a feature gap. |

### 10.3 The pattern

Every gap above is one of three shapes, all already named in this project's history:

1. **Doc lag** (G1, G2, part of G3) — the README's front matter (§1–§14, Parts I–VIII) predates `SpiralOrchestrator` and was never rewritten; newer Parts append rather than correct.
2. **"Wired but not the failing path" / "built but not loaded"** (G3 load step, G5, G7a) — the same class as MK12's "recovery code that exists but isn't called" and MK13 §1 finding 1 ("state keyed to a path needs the pin at every move site"). The M3U8s get written; nothing loads them. The reorg pin exists in `audit.py`; `walkman_reorganize.py` never got it.
3. **Root-caused, scoped, not yet done** (G4 mTLS, G6 exhaustive run, G7b genre-source) — real work items with a known cause, waiting on a priority call or a connected device.

### 10.4 Doc actions — DONE 2026-09-09

- `README.md` §6 → stale-warning callout added above the 5-row table, pointing to Part XII §95 + §88. **Done.**
- `README.md` §7 → lead callout added: `▶ START SYNC` runs the spiral; the 9 stages describe `⚡ FULL PIPELINE` + the `SPIRAL_ENABLED=False` fallback only. **Done.**
- `README.md` §9 → Method 0 (LocalSend) marked "currently non-functional — device requires mutual TLS, client is plain-HTTP (2026-08-22)." **Done.**
- `README.md` → new **Part XII** ("What Actually Works Today") — human-facing correction sheet for §6/§7/§9, links here for the contract. **Done.**
- `MEMORY.md` → `project_pipeline_state.md` pointer updated: playlists/completeness wired into the spiral 2026-09-02; remaining gap is the manual load / re-star step. **Done.**
- `docs/md_to_docx.py` → committed; `SDD_MK13.docx` rebuilt from this file. **Done.**

### 10.5 Remediation specs — acceptance criteria

Each criterion is a concrete, checkable end state. "Verified" means the check ran
against a connected `NW-ZX500Series`, not just headless. An agent picking up a gap
implements against this list.

**G1 — button inventory in the docs**
- [ ] `README.md` §6 no longer presents a button list it claims is complete (callout added — sufficient for now), OR §6's table is regenerated from `main.py` and matches the live count.
- [ ] Part X §88 (or a new appendix) carries a generated `button → thread → stage/tool` table covering every `_btn(...)` / `_tool_btn(...)` in `main.py`.
- Non-goal: enumerating all ~93 in README prose.

**G2 — the "9 stages" narrative**
- [x] A reader landing on §7 is told, before the stage list, that `▶ START SYNC` runs the spiral. (callout added)
- [ ] Part IX §79 (or a new §) documents `_STAGE_MATRIX` verbatim — every mode, every stage, execution order, the revolution model — so §7 can stay as legacy-only reference.

**G3 — playlists & favorites**
- Target contract: after a `full` or `curate` run with a connected device, playlists load and favorites are correct with **at most one explicit GUI prompt** — never a silent log WARNING as the only signal.
- [ ] `favsync` triggers the device "Update database" rescan itself (UI-tap automation exists in `walkman_app_refresh.py` / `walkman_favplaylist_apply.py` — wire it in).
- [ ] `favsync` auto-runs the deleted-favorite re-star queue when non-empty (it already writes `*_restar*.json`).
- [ ] Decision recorded here: port legacy `smart_playlists()` (streaming-history) into a spiral stage, or declare it dropped.
- [ ] Verified: one Spotify playlist + its track count match in-app after a run, zero manual taps beyond the one prompt.

**G4 — LocalSend mutual TLS**
- Target contract: LocalSend either works over mTLS, or is removed from the transport dispatcher and the docs. No middle state.
- [ ] `localsend_transfer.py` generates/persists a client cert and completes LocalSend's pairing flow, OR `LOCALSEND_ENABLED` + the dispatcher branch are deleted and README §9 Method 0 becomes a historical note.
- [ ] `transport_selftest.py` LocalSend step passes a real send+move, OR is removed.
- [ ] No code path silently attempts LocalSend and swallows a TLS error as "unreachable."

**G5 — reorganize favplaylist pin**
- Target contract: no GUI-reachable stage moves or deletes a favorited/playlisted file without honoring `walkman_dedup._load_favplaylist_protected_paths()`.
- [ ] `walkman_reorganize.reorganize_device()` loads the protected set and (a) never deletes a protected file, (b) forces a protected file's destination to its current path (the same pin `audit.py` applies at its 4 sites).
- [ ] Test: a protected file in a reorg plan is left in place.
- [ ] Verified: a dry-run `reorganize` over the live library reports 0 protected-file moves.

**G6 — first full `curate` / `--exhaustive` run**
- [ ] `🧹 CURATE LIBRARY` with Dry-run ON completes end-to-end against the device, exit 0, canary passes, no unhandled exception.
- [ ] One real dry-run stage (`album_normalize --exhaustive`) produces a sane plan (flagged folders genuinely have scrambled TRCK tags).
- [ ] A real `--exhaustive` run; then IGOR / Late Registration / NOIR verified in-app to play in order after a rescan.
- [ ] `progress.md` cont.≥52 records the run outcome.

**G7 — smaller items**
- G7a stats bar: [ ] a progress callback updates the bar mid-run, OR §6 is corrected to say counts land at the end (the callout covers the doc side for now).
- G7b genre source: [ ] `genre_client` writes a real provider name into `.genre_cache.json` `source` (Task 33 Part C); [ ] a fresh run logs `graph=on` in Rev 2/3.
- G7c `_consolidate_duplicate_folders`: [ ] folder-key becomes `(norm_artist, norm_album)` from tags, not last-path-component; [ ] two same-titled albums by different artists are not merged in a dry-run.
- G7d `pick_storage_balanced`: [ ] deleted, OR a one-line comment in `adb_transfer.py` points to `walkman_storage_rebalance.py` as the live mechanism.
