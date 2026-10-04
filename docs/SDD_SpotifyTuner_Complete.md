Software Design Document

# SpotifyTuner — Sony Walkman NW-ZX500 Sync & Curation Agent

**Document type:** Comprehensive Software Design Document (master / consolidating)
**Document version:** 1.0 (2026-09-09)
**Authoritative build:** `SDD_SpotifyTuner_Complete.docx` (rebuilt from this file via `docs/md_to_docx.py`)
**Codebase:** `C:\Users\FeisalK\WalkmanZX500 SpotifySync\SpotifyTunerMK12` — git repo, `src/` layout, ~120 flat-imported modules
**Target hardware:** Sony Walkman **NW-ZX500Series** (NW-ZX507), Android 9, non-rooted, locked bootloader, `com.sony.walkman.highresmediaplayer`

**Development team:**
- Feisal Kiiru — owner / operator / product direction
- AI pair-programming agents (Claude Code sessions, and one concurrent second agent session for parts of Tasks 8–29) — implementation, root-cause analysis, verification

**Distribution clause:**
This document is a personal-project engineering record. It contains no third-party proprietary information. Credentials that appear in older companion documents (streamrip Deezer ARL, Botpress logins in unrelated docs) are not reproduced here; where a secret is referenced it is named, never quoted.

---

## Revision history

This SDD consolidates and supersedes the per-era design documents listed in Appendix A. It is the first document to cover the entire lifecycle (Rev 1 → Part XII) in one place.

| Revision | Date | Affected pages | Explanation of change |
|---|---|---|---|
| 1.0 | 2026-09-09 | All | Initial consolidated master SDD. Merges: `README.md` Parts I–XII; `SDD_MK12.md`; `SDD_MK13.md` (incl. its §10 feature-gap register); `SDD_MK37_MK37_1_MK37_2.md`; the `docs/sdd_history/` archive (Rev 4 → MK22); and `task_plan.md` / `progress.md` / `findings.md` (Tasks 1–40, ~90 work sessions, 2026-07-12 → 2026-09-09). Structured to the corporate SDD template (Scope / Overview / Architecture / Data Design / Functionality / Conclusion) with project-specific Version History, Bug & Incident Register, Task Ledger, and Feature-Gap Register sections added. |

**Prior document lineage** (each was authoritative for its era; none is restated in full here — see Appendix A):

| Doc | Era covered | Superseded by this SDD for |
|---|---|---|
| `SDD_SpotifyTunerMK4_Rev14.docx` | Rev 3–4 | Version History §6.2 |
| `walkman_sdd_rev6…rev12` (`docs/sdd_history/`) | Rev 5–12 | Version History §6.2 |
| `walkman_sdd_MK6.0…MK6.9`, `MK8` | MK6/MK8 point releases | §6.2, Incident Register §7 (LOG_17) |
| `walkman_sdd_MK15…MK22` | MK26–MK36 (renumbered) | §6.4–§6.7 |
| `SDD_MK37_MK37_1_MK37_2.md` | MK37–MK39.1 | §3.5, §6.8 (summary only — that doc stays authoritative for the mediator/gate internals) |
| `SDD_MK12.md` | MK11/MK12, Tasks 1–14 | §6.9 |
| `SDD_MK13.md` | MK13, Tasks 30–35 + §10 feature gaps | §6.10, §9 |

---

## Table of contents

1. **Scope** — purpose, audience, system identification, document relationships
2. **Overview** — what it does, design doctrine, operational workflow, user journeys, separation of concerns, glossary
3. **Software Architecture** — runtime topology, the dispatcher pattern, the two orchestrators, the semantic-integrity stack, dev environment, SBOM, repository layout, module reference, class/data structures
4. **Data Design** — in-memory objects, the on-device state model, persistent state files, caches, IPC, schemas, the config surface
5. **Software Functionality** — capabilities, the sync pipeline, the curation pipeline, audit, download, genre, playlists & favorites, the GUI, operator tooling
6. **Version History** — numbering schemes, then every Rev and every MK, era by era
7. **Bug & Incident Register** — per-incident: symptom / root cause / fix / verification
8. **Task Ledger** — `task_plan.md` Tasks 1–40, condensed
9. **Current State & Feature-Gap Register** — what the docs claim vs what is wired (from `SDD_MK13.md` §10), with acceptance criteria
10. **Conclusion** — architectural assessment, hard limitations, roadmap, risks, success metrics
- **Appendix A** — companion documents & SDD lineage
- **Appendix B** — log markers & diagnostic signatures
- **Appendix C** — the `state/` directory file catalog

---

# 1. Scope

## 1.1 Document purpose and scope

This document is the single authoritative design record for the SpotifyTuner system: a Windows desktop application that keeps a Sony Walkman NW-ZX500's music library synchronised with a user's Spotify account — downloading missing tracks from streaming sources, writing hardware-correct metadata, transferring files to the device, reconstructing playlists and favourites the device firmware will not let a PC write directly, and continuously auditing and curating the ~8,000-file on-device library for completeness, correct tags, de-duplication, cover art, and correct album ordering.

It covers **the whole lifecycle**: from Rev 1 (a CSV-driven tag writer, early 2025) through the `src/` reorganisation and git migration of 2026-09-08 and the feature-gap reconciliation of 2026-09-09. Where earlier documents (Appendix A) went deep on a single era, this document's job is breadth and continuity — every revision, every documented bug and incident, every planning task, in one place, cross-referenced.

**In scope:** architecture; data and state model; every functional subsystem; the complete version history; every documented bug/incident with root cause and fix; the task ledger; the current known gaps between documentation and wired behaviour; hard hardware/firmware constraints; roadmap.

**Out of scope:** step-by-step setup instructions (those live in `README.md` §3–§4, which remains the human quick-start guide); the line-level internals of the MK37–39 mediator/gate stack (`SDD_MK37_MK37_1_MK37_2.md` stays authoritative there); provider API reference material.

## 1.2 Intended audience

Per the README-vs-SDD distinction the project follows: `README.md` is the human welcome and quick-start; **this SDD is the formal contract** — for a developer (human or AI agent) picking up the codebase, for planning the next change, and for adjudicating "does the code actually do what the docs say." Sections 3–5 and 9 are the load-bearing reference; sections 6–8 are the historical record that explains *why* the architecture looks the way it does.

## 1.3 System identification and naming

| Name in the wild | Refers to |
|---|---|
| SpotifyTuner, SpotifyTunerMK12, "the tool", "the agent" | this system |
| "Walkman Sync Agent (Rev 14.9.11)" | the GUI window title string (drifts behind the real revision — see §7 incident *stale-title*) |
| NW-ZX500, NW-ZX507, ZX500Series, "the Walkman", "the device" | the target hardware. `adb getprop ro.product.model` = `NW-ZX500Series` (verified 2026-09-09). Docs use all four interchangeably. |
| MK11, MK12, MK13, MK17, MK26–MK39 | *era* labels, not a single linear version counter — see §6.1 |
| "the spiral", `SpiralOrchestrator` | the current pipeline engine (default since `SPIRAL_ENABLED=True`) |
| "the legacy pipeline", `WalkmanSyncAgent.run_sync()` | the pre-spiral waterfall, now reachable only via the `⚡ FULL PIPELINE` button |

## 1.4 Relationship to other documents

- `README.md` — human-facing. Parts I–XII are a chronological narrative; §1–§14 are the quick-start. **Part XII of the README is the human-facing twin of §9 of this document.**
- `CLAUDE.md` — the agent execution profile (Council of Two skills: `planning-with-files` for planning, `ponytail` for minimal implementation; `gbrain` as the cross-session knowledge layer). Also the authoritative statement of the `src/` layout and path rules.
- `task_plan.md` / `progress.md` / `findings.md` — the live planning-with-files record. Authoritative for "what is true right now" and "what is mid-flight"; this SDD is authoritative for the settled design.
- `docs/sdd_history/` — the archived per-era SDDs (`.docx`), Appendix A.

---

# 2. Overview

## 2.1 What the system does

Given a Spotify account (live via OAuth, or an offline "Account Data" export) and a connected Walkman, one button (`▶ START SYNC`) will:

1. Work out which of the user's Liked Songs, saved albums, and playlist tracks are **not** already on the device.
2. **Download** the missing ones from a waterfall of free streaming sources (TIDAL, Deezer via streamrip, QQ Music, yt-dlp, others), preferring lossless.
3. **Enrich** every track with genre (a multi-provider waterfall plus a graph-inference layer plus an album/artist consolidation pass), release year, cover art, and correct track/disc numbers.
4. **Tag** every file with ZX500-correct metadata — ID3v2.3 (the firmware silently ignores v2.4), `TPE2` AlbumArtist, baseline-JPEG cover art ≤500 px, features folded into the title.
5. **Transfer** the files over ADB (primary) or Windows COM/MTP (fallback), verifying each by size/hash.
6. **Reconstruct playlists** as `.m3u8` files the device scanner imports, and **re-apply favourites** via on-screen UI automation (the firmware exposes no writable favourites API).
7. **Audit** every file already on the device against fresh metadata and rewrite anything wrong.
8. **Curate** the library — merge split album folders, de-duplicate within albums, backfill missing cover art and year tags, fix scrambled track-order tags, rebalance storage between internal and SD.

The user's constraint set has been constant for the life of the project: **free sources only, FLAC preferred, unattended overnight operation, no manual dialog-clicking, and never silently lose a file.**

## 2.2 System philosophy / design doctrine

The architecture was not designed up front; it accreted under pressure, and every major structural decision is traceable to a specific failure (see §6, §7). Five doctrines emerged and now govern new work:

1. **The device is the source of truth, and it lies.** MTP, ADB, and the Windows COM stack are *eventually consistent at best, sometimes non-consistent, occasionally deceptive* (MK33 CTO verdict). `CopyHere` returns success on a zero-byte write; `adb push` exits 1 on a benign warning; a device scan returns 0 files because USB burped. Every device operation is verified, and the system reconciles observed state rather than assuming its commands worked (MK34).

2. **State keyed to a file path needs the guard at every site that touches that path.** The recurring bug class — from MK11's "recovery code exists but isn't wired into the failing path" to MK13's audit incident (the favourites pin was at 1 of 4 move sites) — is *coverage*, not logic. New destructive code must enumerate every path that reaches it.

3. **Semantic writes are contained.** After a genre-inference incident turned hundreds of tracks "Afrobeats", MK38.0 froze *all* inference-sourced writes to semantic fields at the call-site level (fails closed, 3-way-AND to unlock). MK39 made that freeze enforceable with a mutagen-boundary gate that hard-fails any unmediated tag write. Human intent expressed as filenames/folders is a recognised canonical source; a database's guess is not.

4. **The laziest correct change wins** (`ponytail`). Reach for stdlib before a dependency, an existing abstraction before new code, one line before fifty. Most historical "fixes" were wiring an existing primitive into the path that needed it, not new logic.

5. **The filesystem is memory that survives a crash** (`planning-with-files`). Long unattended runs checkpoint to disk (`.deep_clean_progress.json`, `sync_state.db`, per-tool `*_state.json`); planning and findings live in `task_plan.md` / `progress.md` / `findings.md` so a `/clear` or a mid-run Windows Update reboot loses at most one batch.

## 2.3 Operational workflow

There are **two** pipelines. `config.SPIRAL_ENABLED` (default `True`) selects which one the main buttons run.

### 2.3.1 The spiral pipeline (current — `SpiralOrchestrator`)

`▶ START SYNC` → `main._sync_thread` → `_spiral_run("full")` → `SpiralOrchestrator.run()`.

The orchestrator runs a set of **stages** (from `_STAGE_MATRIX[mode]`) across **three "revolutions"**. A revolution is a genre-resolution risk ladder, not a file-processing ladder: `_GENRE_DEPTH = {1: 4, 2: 7, 3: 8}` unlocks progressively more genre sources (Rev 1: cache + 3 free APIs; Rev 2: + graph inference from Rev 1's confident results; Rev 3: + AI, quota-gated). Only the `download` stage is cohort-filtered per revolution; `reorganize` and `audit` run unfiltered each revolution (deliberate, for genre-tier quota economy — see §7 Task 2).

`_STAGE_MATRIX["full"]` (19 stages): `dedup_hard, dedup_soft, completeness, download, transfer, tag, audit, reorganize, catalog_scoped, duration_verify, mislabel_fix, desplinter, deluxe_merge, fav_upgrade, covers, year_backfill, storage_rebalance, album_normalize, favsync`.

Modes: `full`, `download`, `audit`, `reorganize`, `curate`. See §5.2/§5.3 for the per-stage detail.

### 2.3.2 The legacy pipeline (`WalkmanSyncAgent.run_sync()`)

Reachable only via `⚡ FULL PIPELINE` → `main._full_pipeline_thread`. A 9-stage waterfall (Stage 0 Download → Stage 8 Audit) wrapped in a 5-stage dedup/sync/reorg/audit shell. This is what `README.md` §7 documents. It is the only path that still runs the streaming-history "smart playlists" generator.

### 2.3.3 The transport dispatcher

Both pipelines call `mtp_transfer.copy_file_to_device(...)`, which routes: LocalSend (if `LOCALSEND_ENABLED` and destined for internal storage — currently non-functional, §9 G4) → ADB (`adb_transfer.py`) → Windows COM/MTP (`mtp_transfer_com.py` / `wpd_transfer.py`). Callers do not know which backend ran.

### 2.3.4 The semantic-integrity stack (always on, underneath both)

Every tag write passes through `mk37_wiring.py` → the mutagen-boundary gate (`mk39_*`) → the MK38.0 freeze check. An unmediated write to a semantic field raises. Destructive file operations route through `mk37_wiring.idempotent_destructive_op` / `transactional_dedup`.

## 2.4 User journeys

| Journey | Trigger | Path |
|---|---|---|
| **Everyday sync** | `▶ START SYNC` | spiral `full` — download missing, tag, transfer, playlists, audit |
| **Batch download, transfer later** | `⬇ DOWNLOAD ONLY` | spiral `download` — Stage 0 + tag + transfer, no full audit sweep |
| **Fix on-device metadata** | `🔍 AUDIT ONLY` | spiral `audit` — re-read every device file, rewrite drifted tags, backfill covers/years |
| **Tidy folder structure** | `🔀 REORGANISE` | spiral `reorganize` — dedup soft + canonical `Artist/Album/` moves + storage rebalance (**no favourites pin — §9 G5**) |
| **Full library clean-up** | `🧹 CURATE LIBRARY` | spiral `curate` — fills + de-splinter + dedup + covers + year + album-order + favsync; honours the Reorganise-screen Dry-run checkbox |
| **Legacy full run incl. smart playlists** | `⚡ FULL PIPELINE` | `WalkmanSyncAgent.run_sync()` — the only path for streaming-history playlists |
| **One curation stage** | its Tools-panel button, or `python src/cli_runner.py run-tool <script>` | a single standalone tool with a dry-run/EXECUTE pair |
| **Diagnostics** | `python src/preflight_check.py` / `transport_selftest.py` / `walkman_inspect.py` | environment/transport/state checks without starting a sync |

## 2.5 Separation of concerns

| Layer | Modules (representative) | Responsibility |
|---|---|---|
| **Launcher** | `run.py` | put `src/` on `sys.path`, call `main.main()` |
| **GUI** | `main.py` (~4,600 lines, ~93 buttons) | Tk shell, thread orchestration, the Tools panel, log pane, config editors |
| **Orchestration** | `spiral_orchestrator.py`, `walkman_sync.py` (legacy), `cli_runner.py` | stage sequencing, revolution loop, cohort filtering, subprocess isolation of heavy tools |
| **Source of intent** | `spotify_client.py`, `spotify_local_data.py`, `streaming_history.py` | build `track_map` from Spotify (live or offline export) |
| **Download** | `downloader.py`, `web_download.py`, provider shims | the provider waterfall, per-provider adaptive timeouts, circuit breakers, format preference |
| **Metadata** | `genre_client.py`, `genre_graph.py`, `ai_helper.py`, `cover_art.py`, `id3_helpers.py`, `metadata_enricher.py`, `acoustid_client.py` | genre waterfall + graph + consolidation, AI inference, cover normalisation, ID3v2.3 write helpers |
| **Device model** | `device_library.py`, `device_index.py`, `device_inventory.py`, `sync_planner.py`, `device_scrub.py`, `free_space_check.py` | structured on-device index, the diff planner, blocker removal, space checks |
| **Transport** | `mtp_transfer.py` (dispatcher), `adb_transfer.py`, `mtp_transfer_com.py`, `wpd_transfer.py`, `localsend_transfer.py`, `deferred_transfers.py` | move files to/from the device, verify, fall back |
| **Curation tools** | `walkman_dedup.py`, `audit.py`, `walkman_reorganize.py`, `walkman_promote.py`, `walkman_desplinter.py`, `walkman_deluxe_merge.py`, `walkman_fav_upgrade.py`, `walkman_cover_fill.py`, `walkman_year_backfill.py`, `walkman_storage_rebalance.py`, `walkman_album_normalize.py`, `walkman_incompleteness_scan.py`, `catalog_fill_scoped.py`, `mislabel_redownload.py`, `duration_verify*.py` | the standalone, dry-run-by-default library-shaping tools |
| **Playlists & favourites** | `walkman_playlist_import.py`, `walkman_favplaylist_apply.py`, `walkman_app_refresh.py` | `.m3u8` writer, UI-tap favourites automation, device DB rescan |
| **Semantic integrity** | `mk37_wiring.py`, `mk38_0_semantic_write_barrier.py`, `mk39_*`, `mk34_*`, `mk35_*`, `mk36_*` | the mediator, the freeze, the reconciliation engine, trust/capability/policy |
| **Resilience** | `preflight.py`, `session_guard.py`, `resource_monitor.py`, `dialog_watcher.py`, `sync_state.py` | environment cleanup, Windows-Update detection, GDI-handle watchdog, dialog auto-dismiss, per-file status DB |
| **Config & state** | `config.py` (~1,540 lines), `state/` (gitignored) | the flat flag namespace, all runtime JSON/db/lock |

## 2.6 Definition of terms

| Term | Definition |
|---|---|
| **ID3v2.3 vs v2.4** | Two ID3 tag versions. The ZX500 firmware **silently ignores v2.4** — fields show blank, no error. All writes must be v2.3, and mutagen's `save(v2_version=3)` is not enough: it silently drops v2.4-only frames unless `update_to_v23()` is called first (§7 Hypothesis B). |
| **TPE2 / AlbumArtist** | The ID3 frame the Walkman uses to group tracks into albums. Missing it splinters an album into one-track entries. Mandatory since Rev 2. |
| **POPM / RATING** | Popularimeter frame (MP3) / RATING Vorbis comment (FLAC). Written at max value for Liked Songs as a cross-player "this was liked" marker — it does **not** drive the Walkman's own hearts. |
| **`is_favorites`** | A column on the `tracks` table inside the Sony player's private `media.db`. Not writable over MTP/ADB on a non-rooted device. Re-applied via UI automation. Survives a DB rebuild (content-matched); a *deleted* file loses its star, a *moved* one keeps it. |
| **track_map** | The central in-memory dict: `{playlist_name: [track dicts]}`. Each track dict carries `id, title, artist, artists, album, album_artist, album_id, is_liked`. Built by `spotify_client` or `spotify_local_data`. |
| **cohort / revolution** | The spiral runs 3 revolutions; each unlocks more genre sources (`_GENRE_DEPTH`). "Cohort" is the per-revolution subset of tracks the `download` stage processes. |
| **`_STAGE_MATRIX`** | `dict[mode -> frozenset[stage]]` in `spiral_orchestrator.py` — the authoritative statement of which stages each mode runs. |
| **canonical folder / path** | `Music/<Artist>/<Album>/` on the device. Splinters are the same album also present as `Music/<Album>/` or `Music/Music/<Album>/`. |
| **the pin / favplaylist-protected** | `walkman_dedup._load_favplaylist_protected_paths()` — the set of on-device paths that are favourited or in a playlist. Destructive tools must skip these (or move-not-delete). |
| **the freeze** | `mk38_0_semantic_write_barrier.is_frozen()` — defaults `True`, blocks all inference-sourced semantic writes. Unlocks only on a 3-way AND (override active AND hardened-mode unlocked AND `MK38_0_ALLOW_SEMANTIC_WRITES=1`). |
| **the mediator / the gate** | `mk37_wiring.py` (single integration point for all destructive/semantic ops) + the MK39 mutagen-boundary monkey-patch that hard-fails any tag write not routed through it. |
| **splintering** | One album appearing as several library entries — from missing TPE2, from `track_number="1"` on every track, from folder splits, or from per-track genre disagreement. |
| **the waterfall** | Any ordered provider-fallback chain. Download waterfall: `tidaldl → tidaldl_url → qqdl → monochrome → tiddl → spotiflac → streamrip → ytdlp → spotdl`. Genre waterfall: `override_dict → cache → Last.fm → TIDAL → Discogs → MusicBrainz → genre_graph → AI`. |
| **the dispatcher** | `mtp_transfer.py` — the transport router. One function change (`copy_file_to_device`) added LocalSend as a third backend without touching any caller. |
| **spiral / legacy** | The two pipelines. Spiral = `SpiralOrchestrator` (default). Legacy = `WalkmanSyncAgent.run_sync()` (⚡ FULL PIPELINE only). |
| **the LOG_NN files** | Numbered production run logs (LOG-8 … LOG_17_2, LOG_16_1, etc.) — the evidence base for the Rev 14.x fix series. Not in the repo; referenced in §7. |
| **`.deleted/`** | `<storage>/Music/.deleted/<original-subpath>/` — where soft-deletes go, hierarchy preserved, for review before a hard purge. |
| **the Council of Two / Three** | *Two*: the `planning-with-files` + `ponytail` skill pair (`CLAUDE.md`). *Three*: the Architect / QA Lead / Ops Engineer review framing used for the MK11/MK12 era. |
| **gbrain** | The cross-session knowledge layer (PGLite-backed MCP server) — device troubleshooting history, resolved bugs, decisions that outlive one session's planning files. |

---

# 3. Software Architecture

## 3.1 High-level architecture

The system is a **single-process Tk desktop application** that spawns **isolated subprocesses** for heavy or leak-prone device work, talking to the Walkman over **two interchangeable transports** (ADB, COM/MTP) behind **one dispatcher**, with **all metadata writes funnelled through a mediator** that enforces a semantic-write freeze.

```
                          ┌─────────────────────────────────────────────┐
   run.py  ──────────────▶│  main.py  (Tk GUI, ~93 buttons, 6 threads)  │
   (sys.path shim)        └───────────────┬─────────────────────────────┘
                                          │ spawns thread per action
                    ┌─────────────────────┴───────────────────┐
                    ▼                                          ▼
        SpiralOrchestrator  (default)              WalkmanSyncAgent.run_sync()
        _STAGE_MATRIX[mode], 3 revolutions          (legacy — ⚡ FULL PIPELINE only)
                    │                                          │
                    │  heavy tools run as subprocess           │
                    │  (cwd=SRC_DIR): cli_runner.py run-tool   │
                    ▼                                          ▼
        ┌──────────────────────────────────────────────────────────────┐
        │  metadata:  genre_client · genre_graph · ai_helper · cover_art │
        │  tags:      id3_helpers  ──▶  mk37_wiring  ──▶  mutagen gate    │
        │                                  │  ▲                          │
        │                                  ▼  │ MK38.0 freeze (fails closed)
        │  device model:  device_library · device_index · sync_planner   │
        └───────────────────────────────┬──────────────────────────────┘
                                        ▼
                          mtp_transfer.py  (dispatcher)
              ┌──────────────┬───────────────┬────────────────┐
              ▼              ▼               ▼                ▼
        localsend_transfer  adb_transfer   mtp_transfer_com   wpd_transfer
        (WiFi, internal,    (ADB — primary) (Shell.Application (PowerShell
         currently broken)                   COM — fallback)    IPortableDevice)
              └──────────────┴───────────────┴────────────────┘
                                        ▼
                          Sony Walkman NW-ZX500Series
                    /storage/emulated/0/Music  +  /storage/<UUID>/Music
                    com.sony.walkman.highresmediaplayer  (private media.db)
```

## 3.2 Runtime topology

- **`run.py`** — not a package entry point. Puts `<repo>/src` on `sys.path`, then `from main import main; main()`. (The `#!/usr/bin/env python3` shebang was removed 2026-09-09 — it broke VS Code Code Runner on Windows.)
- **`src/`** — ~120 `.py` modules, **flat-imported** (`import config`, `import walkman_dedup as wd`). Not `src.config`. `src/` reaches `sys.path` via `run.py`, `tests/conftest.py`, or a script's own directory when run directly.
- **Interpreter** — anaconda **base** (`C:\Users\FeisalK\anaconda3\python.exe`), the only one with `spotipy` + `mutagen` + `pywinauto`. Not `.venv_spotiflac` (isolated spotiflac-3.8.0 sandbox), not the `spotify2mp3_env` conda env.
- **`state/`** — all runtime JSON/db/lock. `config.BASE_DIR` is redefined to `STATE_DIR`, so `config.BASE_DIR / "x.json"` == `state/x.json`. Gitignored.
- **`config.PROJECT_ROOT / SRC_DIR / STATE_DIR / OUTPUT_DIR / REPORTS_DIR / LOG_DIR / DATA_DIR`** — the path anchors. New code writes state to `STATE_DIR`, reports to `REPORTS_DIR`, never `Path(__file__).parent`. Subprocess launches of sibling scripts use `cwd=config.SRC_DIR`.
- **Subprocess isolation** — `spiral_orchestrator._run_tool`, `cli_runner.py run-tool`, and `main.py`'s 3 `Popen` sites run heavy tools as child processes (`cwd=SRC_DIR`, absolute script paths). Rationale: a full device scan + thousands of ADB round-trips in the long-lived GUI process compounds COM/handle leakage (§7 Task 4, Rev 14.5).

## 3.3 The dispatcher pattern (transport)

`mtp_transfer.py` is a ~540-line **thin router**. At import it tries `import adb_transfer`, probes whether the device is visible to ADB, and routes every operation. Callers (`walkman_sync`, `audit`, `walkman_reorganize`, `downloader`, `walkman_dedup`, and every curation tool) call a unified API — `copy_file_to_device`, `delete_file_on_device`, `rename_file_on_device`, `scan_device_audio` — and never learn which backend ran.

This is the one part of the architecture that has **not** drifted from its stated intent (2026-07-30 structural assessment). It is why:
- Rev 8's COM→ADB switch was a router change, not a per-caller change.
- MK12's LocalSend addition was *one function* (`copy_file_to_device`), not every caller.
- Workload-aware routing (Rev 14: `set_workload("bulk"|"audit")`) and dialog-burst failover (Rev 14) plug in at the router.

Backends:
| Backend | Module | Role | Status |
|---|---|---|---|
| ADB | `adb_transfer.py` (~1,660 lines) | **primary**. `adb push` + `adb shell`. Synchronous, Unicode-safe, clear errors. Also owns the full ADB-over-WiFi lifecycle (`connect_wifi`, `reconnect_wifi_if_configured`, `get_device_state`, `reset_adb_pairing`, `diagnose_windows_driver`). | Working; the confirmed production default |
| COM / MTP | `mtp_transfer_com.py` | **fallback**. `Shell.Application.CopyHere` — asynchronous (poll loop, 30 s), single-threaded (`_MTP_DEDUP_LOCK`), non-ASCII source paths silently abort. | Working fallback; degrades after ~3–4 scans (needs Explorer restart) |
| WPD | `wpd_transfer.py` | PowerShell `IPortableDevice` path + `Shell.Application` COM. Subprocess-isolated with a quiet-timeout + max-duration dual guard (§7 Task 4). | Used as a COM sub-path; the real `IPortableDevice` code is effectively dead (device fails on it) |
| LocalSend | `localsend_transfer.py` | WiFi/HTTP push, **internal storage only**, send-then-`adb mv`. | **Non-functional** — device now requires mutual TLS; client speaks plain HTTP (§7, §9 G4). `LOCALSEND_ENABLED=False`. |
| Deferred | `deferred_transfers.py` | files > `MAX_MTP_FILE_SIZE_MB` (100) are written to `deferred_transfers.txt` for the user to move manually (COM hangs on large files). | Working |

## 3.4 The two orchestrators

### 3.4.1 `SpiralOrchestrator` (`spiral_orchestrator.py`, default)

- Parameterised by `mode` (`full`/`download`/`audit`/`reorganize`/`curate`). `self._stages = set(_STAGE_MATRIX[mode])`.
- `run()` → `_canary()` (ADB probe for device-touching modes) → the revolution loop (3×) → post-revolution stages (`reorganize`, metadata-completeness dedup, `fav_upgrade`, tail tools, `favsync`) → internal-storage manifest snapshot.
- `_run_revolution(rev)`: builds the genre graph after Rev 1 (moved *outside* the cohort-empty branch — §7 Task 3 / cont.28); `download` stage cohort-filtered by `_filter_track_map`; `tag`/`audit` run full.
- `_run_tool(label, script, extra=[], exec_flag=…)`: subprocess a curation tool, stream stdout to the log, honour `self._dry_run` and `self._cancel`.
- `completeness` stage (Rev 1 only): `album_completeness.run_completeness_pass()`, ranked by `rank_followed_artists()` (liked-track engagement).
- `favsync` stage (post-revolution): `cli_runner build-favorites-playlists-plan` → `walkman_playlist_import.py`. **Writes M3U8s; cannot load them** — logs a WARNING to manually trigger the device rescan and re-star (§9 G3).

### 3.4.2 `WalkmanSyncAgent.run_sync()` (`walkman_sync.py`, legacy)

The Stage 0–8 waterfall `README.md` §7 documents. Contains the streaming-history "smart playlists" generator (`smart_playlists()` off `streaming_history.py`) and the legacy album-completeness "Stage 0.7" — **neither was ported to the spiral in full** (§9 G3). Its `run_sync()` calls from `_audit_thread`/`_reorganize_thread`/`_sync_thread` are **dead code** while `SPIRAL_ENABLED=True`.

## 3.5 The semantic-integrity stack

Summarised here; `SDD_MK37_MK37_1_MK37_2.md` is authoritative for internals.

```
   any code wanting to write a tag
              │
              ▼
   id3_helpers  (save_easy_mp3 / save_v23_id3 / write_zx500_tags)
              │
              ▼
   mk37_wiring.py         ← single integration point (MK37 consolidated MK15/34/35/36 here)
              │
              ▼
   MK39 mutagen-boundary gate   ← monkey-patches mutagen's save; HARD-FAILS any
              │                    write that did not come through mk37_wiring
              ▼
   mk38_0_semantic_write_barrier.is_frozen()   ← defaults True; blocks inference-
              │                                   sourced writes to semantic fields
              ▼
   MK34 reconciliation engine   ← for conflicting field values: SourceRef →
                                   NormalizedTrack + FieldProvenance → FieldConflict
                                   → ReconciliationDecision → AuditEvent (.mk34_audit.jsonl)
```

- **MK38.0 freeze** — installed as an emergency hotfix after the "everything became Afrobeats" incident (LOG_17). `is_frozen()` fails closed; unlock requires `with_freeze_override(reason)` + hardened-mode unlocked + `MK38_0_ALLOW_SEMANTIC_WRITES=1`. `activate_spiral_rev3()` is the one scoped-promotion path (Rev 3 AI → canonical, blocked under hardened mode, logged).
- **User-canonical source** — MK39 added a path for recognising filenames/folder names as human intent (a real canonical source) *without* reopening the inference-contamination vector.
- **Destructive ops** — `mk37_wiring.idempotent_destructive_op` / `transactional_dedup` (COPY→VERIFY→COMMIT→DELETE). Every dedup/merge/prune tool routes through these.

## 3.6 Development environment

| Item | Value |
|---|---|
| OS | Windows 11 Pro 26200 |
| Python | 3.12.9 (anaconda base). Also present: `.venv_spotiflac` (spotiflac 3.8.0 sandbox), conda `spotify2mp3_env`, `Python39` — none of which run the app |
| Shell | PowerShell 7 primary; Git Bash available |
| Run the GUI | `python run.py` (with anaconda base active) |
| Run one stage | its GUI button, or `python src/cli_runner.py run-tool <script.py> [flags]` |
| Run the whole curation | `🧹 CURATE LIBRARY`, or `python src/cli_runner.py curate [--dry-run]` |
| Tests | `pytest tests/` — `tests/conftest.py` adds `src/` to path; ~1,341 collected (24 pre-existing ad-hoc-script collection errors) |
| Device link | USB (ADB primary, MTP fallback) or ADB-over-WiFi (`ADB_WIFI_ENABLED`, `192.168.68.63:5555`) |
| External tools on PATH | `adb` (platform-tools), `ffmpeg` (winget), optionally `pwsh` |
| Doc build | no pandoc; `docs/md_to_docx.py` (python-docx) rebuilds the `.docx` |
| VCS | git. `main` is the PR base; `master` the working branch. `.git` ≈ 3.1 MB (state/logs/data/archive/venvs gitignored) |

## 3.7 Software bill of materials

### 3.7.1 Python runtime dependencies (core)

| Component | Version | Usage | Integration status |
|---|---|---|---|
| `spotipy` | latest | Spotify Web API OAuth + fetch (live mode) | Core; bypassed entirely in `OFFLINE_MODE` |
| `mutagen` | 1.48.x | ID3/FLAC/MP4 tag read+write; the `update_to_v23()` call is load-bearing | Core; all writes go through `id3_helpers` → the MK39 gate |
| `Pillow` | 12.x | cover-art normalisation to baseline JPEG ≤500 px ≤90 KB | Optional — passthrough + warning if absent |
| `requests` | 2.x | genre providers, Deezer, LocalSend HTTP, Google scrape | Core |
| `yt-dlp` | 2026.8.x | download provider (the one that actually works most reliably, per 2026-09-03) | Core provider |
| `pywinauto` | latest | dialog watcher (UIA backend), favourites UI-tap automation, Walkman app refresh | Effectively mandatory on Win11 (Fluent dialogs) |
| `tidalapi` / `tidal-dl` / `tiddl` | latest | TIDAL auth + download | Provider; needs periodic token refresh (§7 Rev 14.9.1) |
| `streamrip` | 2.1.x | Deezer (ARL) / Qobuz download | Provider; ARL is a stored credential; MP3-128 due to a streamrip free-account bug |
| `psutil` | latest | process inspection (`py-spy`-adjacent diagnostics), resource monitor helpers | Support |
| `python-docx` | 1.2.0 | `docs/md_to_docx.py` only | Doc tooling |

### 3.7.2 External binaries

| Binary | Source | Usage |
|---|---|---|
| `adb` | Android platform-tools | primary transport, all device shell ops |
| `ffmpeg` | winget (`Gyan.FFmpeg`) | m4a/webm → mp3/flac conversion, raw-AAC repair |
| `pwsh` / `powershell` | Windows | WPD/COM transfer sub-path, Explorer restart, registry checks |
| `py-spy` | pip (ad hoc) | live stack inspection of a hung run (`py-spy dump --pid`) — diagnostic only |

### 3.7.3 External services / data sources

| Service | Usage | Notes |
|---|---|---|
| Spotify Web API | playlists, liked songs, saved albums, album search | Development-mode app; the `/v1/artists` genre endpoint returns 403 (Rev 3/6) |
| Spotify Account Data export | offline `track_map` source | `data/spotify_account_data/`; `OFFLINE_MODE=True` |
| Last.fm, MusicBrainz, Discogs, Deezer, TIDAL | genre + year + tracklist + cover art | genre waterfall; Deezer also drives `album_completeness` and cover-fill |
| Google (scrape) | genre fallback (`_google_genre`) | rate-limited, artist-level cache (Rev 14.9.6) |
| Gemini, Groq (via `ai_helper`) | AI genre/track-number inference | quota-gated; circuit breakers; models decommissioned twice (§7) — `groq/compound*` + `gemini-3.6-flash` current |
| LRCLIB | synced lyrics (Task 8) | working |
| ListenBrainz | discovery (Task 13) | wired; user declined broad use |
| AcoustID / Chromaprint | fingerprint fallback (Task 11) | wired; needs a valid API key |

## 3.8 Repository / file structure

```
WalkmanZX500 SpotifySync/SpotifyTunerMK12/
├─ run.py                       launcher: sys.path shim → main.main()
├─ requirements.txt  README.md  CLAUDE.md
├─ task_plan.md  progress.md  findings.md      planning-with-files, at root
├─ .gitignore  .gitattributes
├─ src/                         ~120 .py — flat-imported application modules
│  ├─ config.py                 PROJECT_ROOT/SRC_DIR/STATE_DIR/…; BASE_DIR=STATE_DIR; ~1,540 lines, ~23 *_ENABLED flags
│  ├─ main.py                   Tk GUI, ~93 buttons, 6 action threads
│  ├─ run.py-callee: main.main()
│  ├─ spiral_orchestrator.py    the spiral; _STAGE_MATRIX; _run_tool subprocess seam
│  ├─ walkman_sync.py           legacy WalkmanSyncAgent.run_sync() (Stage 0–8)
│  ├─ cli_runner.py             CLI entry: modes + `run-tool <script>` delegator (cwd=SRC_DIR)
│  ├─ downloader.py             the download waterfall (~4,300 lines)
│  ├─ genre_client.py  genre_graph.py  ai_helper.py  cover_art.py  id3_helpers.py
│  ├─ device_library.py  device_index.py  device_inventory.py  sync_planner.py  device_scrub.py  free_space_check.py
│  ├─ mtp_transfer.py  adb_transfer.py  mtp_transfer_com.py  wpd_transfer.py  localsend_transfer.py  deferred_transfers.py
│  ├─ audit.py  walkman_dedup.py  walkman_reorganize.py  walkman_promote.py
│  ├─ walkman_desplinter.py  walkman_deluxe_merge.py  walkman_fav_upgrade.py  walkman_cover_fill.py
│  ├─ walkman_year_backfill.py  walkman_storage_rebalance.py  walkman_album_normalize.py  walkman_incompleteness_scan.py
│  ├─ catalog_fill_scoped.py  mislabel_redownload.py  duration_verify.py  duration_verify_categorize.py
│  ├─ walkman_playlist_import.py  walkman_favplaylist_apply.py  walkman_app_refresh.py
│  ├─ mk37_wiring.py  mk38_0_semantic_write_barrier.py  mk39_phase_I_containment.py  (+ mk34_*, mk35_*, mk36_* )
│  ├─ preflight.py  preflight_check.py  session_guard.py  resource_monitor.py  dialog_watcher.py  sync_state.py
│  ├─ spotify_client.py  spotify_local_data.py  streaming_history.py  album_completeness.py
│  ├─ metadata_enricher.py  acoustid_client.py  downloads_ingest.py  cohort_classifier.py
│  └─ walkman_inspect.py  transport_selftest.py  adb_delete.py  …
├─ tests/                       84 test_*.py + conftest.py (adds src/ to path)
├─ state/                       ALL runtime JSON/db/lock — gitignored (Appendix C)
├─ outputs/reports/             generated HTML/JSON (catalog_completeness.html, incompleteness.html, …)
├─ docs/
│  ├─ SDD_SpotifyTuner_Complete.md  (this document)  + .docx
│  ├─ SDD_MK13.md  SDD_MK12.md  SDD_MK37_MK37_1_MK37_2.md
│  ├─ md_to_docx.py             md → docx converter (no pandoc on this machine)
│  └─ sdd_history/              archived per-era SDDs (Rev4 → MK22), Appendix A
├─ logs/  data/  archive/       gitignored: logs, Spotify exports, snapshot zips, HiRes decompile
└─ .claude/                     plans, agent settings
```

## 3.9 Module reference (grouped)

The ~120 modules fall into the layers of §2.5. The ones a new developer must understand first:

| Module | Lines | What it owns | Gotchas |
|---|---|---|---|
| `config.py` | ~1,540 | one flat namespace of ~23 `*_ENABLED` flags + all tuning constants + path anchors | flat, no grouping; every task adds 1–2 flags; `BASE_DIR == STATE_DIR` |
| `main.py` | ~4,600 | the GUI, 6 action threads, ~93 buttons, config editors | `_spiral_run(dry_run=)` now threads the flag (was broken for all spiral runs pre-2026-08-22) |
| `spiral_orchestrator.py` | ~1,200 | `_STAGE_MATRIX`, the revolution loop, `_run_tool` | `completeness` Rev 1 only; `favsync` can't load M3U8s |
| `walkman_sync.py` | large | legacy `run_sync()`, `_consolidate_album_genres`, `_write_m3u8`, `smart_playlists` | dead code under `SPIRAL_ENABLED=True` except via ⚡ FULL PIPELINE |
| `downloader.py` | ~4,300 | provider waterfall, `_tag_file` (returns `Path` since Rev 14.9.2), `_safe()` path truncation, adaptive timeouts, circuit breakers | one of three `_safe()` truncation variants (§7 Issue 3) |
| `genre_client.py` | large | genre waterfall, `_google_genre` + artist cache, `_claude_genre_fallback` (Gemini→Groq), `_consolidate_album_genres` helpers, `purge_genre_cache` | 100% of cache rows are `source="phase1"` → graph never trusts them (§9 G7b) |
| `genre_graph.py` | — | confidence-gated weighted voting, purity-weighted playlist edges, starvation fallback | starvation fallback is the genre-bleed mechanism |
| `audit.py` | large | `LibraryAuditor` — the on-device correction pass; 4 folder-restructuring move sites | all 4 now honour the pin (§7 MK13 audit incident); `_consolidate_duplicate_folders` groups by last-path-component only (§9 G7c) |
| `walkman_dedup.py` | large | the dedup engine (3 passes), `_track_keys`, `_load_favplaylist_protected_paths` | Pass 3 (metadata-completeness) silently no-op'd for months (no `score_lookup`) — fixed 2026-08-22 |
| `adb_transfer.py` | ~1,660 | ADB transport + full WiFi-ADB lifecycle + safe-overwrite (`.__ovwtmp` sidecar) | `_adb_cmd` `sh -c` calling pattern once silently broke enumeration project-wide (§7 Task 25); `(result.stdout or "")` |
| `device_library.py` | — | structured `(norm_artist, norm_album) → {titles}` index; `_find_best_entry` | `_find_best_entry` picks ONE folder → undercounts split albums; the completeness matcher uses a flat folder-unioning index instead |
| `mk37_wiring.py` | — | the single integration point for destructive + semantic ops | never bypass; the MK39 gate hard-fails unmediated writes |
| `cli_runner.py` | — | CLI modes + `run-tool` delegator; strips `--flags` from its own `args` at ~line 107 (delegators read `sys.argv` directly) | subprocess `cwd=SRC_DIR` |

## 3.10 Class & data structures

The codebase is mostly function-oriented; the few real classes:

- **`SpiralOrchestrator`** (`spiral_orchestrator.py`) — `__init__(mode, dry_run, cancel, log_callback, sp_client, track_map, liked_ids)`, `run() -> dict[str, dict]` (per-stage stats). Internal: `_stages`, `_track_map`, `_dry_run`, `_cancel` (mutable 1-list), `_run_revolution`, `_run_tool`, `_canary`, `_build_graph`.
- **`WalkmanSyncAgent`** (`walkman_sync.py`) — the legacy agent. `run_sync()`, `_fetch_from_spotify`, `_consolidate_album_genres`, `_write_m3u8`.
- **`LibraryAuditor`** (`audit.py`) — `__init__(log_callback, dry_run, …)`, `run(cancelled_flag)`. `_enumerate_device`, `_audit_one_device_file`, `_audit_device_folder` (shares one `tmp_root` per folder — §7 Task 30), `_consolidate_duplicate_folders`, `_album_genre_cache`. `_log()` must call `self._cb` (didn't, until 2026-08-22 — GUI audit runs were log-silent).
- **`DeviceLibrary`** (`device_library.py`) — `.build()`, `.has_track(artist, album, title)`, `.contains_title(...)`, `_find_best_entry`. Persistent cache at `%TEMP%/.walkman_device_lib_cache.json` (loaded on a 0-file scan — MK8 Bug 2).
- **`DeviceIndex`** (`device_index.py`) — one `adb shell find -maxdepth 3` per session into in-memory sets; `is_file/is_dir/file_size/blocking_files_for_dirs/mark_dir/mark_file/remove`; `RLock`. `is_session_disabled()` (MK17 P3). Empty first enumeration once disabled it for the whole run (§7 Rev 14.9.1).
- **`FileState`** (`sync_operations.py`) — `path, size_bytes, mtime, content_hash`. `sync_planner._coerce_filestates()` coerces bare path strings (§7 Issue 4).
- **MK34 types** (`mk34_reconciliation.py`) — `SourceRef`, `RawRecord`, `NormalizedTrack`, `FieldProvenance`, `FieldConflict`, `ReconciliationDecision`, `AuditEvent`. Engine contract: `ingest → normalize → detectConflicts → resolve → audit → export`.
- **MK35 types** — `PolicyDocument`, capability tokens (`_CAPABILITY_REGISTRY`, `RLock`, 5-min TTL). **MK36** — SQLite-backed durable capability store (L1 in-memory + L2 SQLite, cross-process atomic), runtime fingerprint, 4-phase `LIFECYCLE` audit events, `ObservationLineage(max_chain_length=1000)`.
- **`RunAbortPolicy`** (MK26 C5) — lets any stage request a clean abort without a half-state GUI.

---

# 4. Data Design

## 4.1 In-memory objects

| Object | Shape | Built by | Consumed by |
|---|---|---|---|
| `track_map` | `{playlist_name: [track_dict]}`; `track_dict = {id, title, artist, artists[], album, album_artist, album_id, is_liked}` | `spotify_client.fetch_and_build()` (live) or `spotify_local_data.fetch_and_build_offline()` (offline) — both return `(track_map, liked_ids, saved_album_ids)` | the orchestrator, `downloader`, `genre_client`, the M3U8 writers |
| `__completeness_fill__` | a synthetic playlist key injected into `track_map` holding album-completion tracks | `album_completeness.run_completeness_pass()` | the `download` stage |
| `FileState` | `(path, size_bytes, mtime, content_hash)` | `sync_planner`, `device_snapshot` | `sync_planner.build_sync_plan` |
| `NormalizedTrack` + `FieldProvenance` | one record per track with per-field source attribution | `mk34_reconciliation.normalize()` | `detectConflicts` / `resolve` |
| `DeviceIndex` sets | `{dirs}`, `{file: size}` | one `adb shell find -maxdepth 3` per session | `_mkdir_p`, `copy_file_to_device`, `_navigate` fast paths, `device_scrub` |
| `_ARTIST_GENRE_CACHE` | `{norm_artist: genre|{}}`, session-only | `genre_client._google_genre` | subsequent genre lookups (Rev 14.9.6 A1) |
| the completeness matcher index | flat `norm_album → {fuzzy_norm_title}` unioning **every** folder that maps to an album name | `cli_runner artist-completeness-report` | `catalog_fill_scoped` (NOT `DeviceLibrary._find_best_entry` — it undercounts splits, §7 MK13) |

## 4.2 The on-device state model (the hard constraint)

The whole architecture's shape follows from one fact: **`com.sony.walkman.highresmediaplayer` keys every piece of state to a specific on-device file at a specific path, and there is no root and no exported ContentProvider.**

| State | Where the player keeps it | Can a PC write it? | Workaround |
|---|---|---|---|
| tags (title/artist/album/genre/year/track#) | read from the file on scan | **yes** — write the file, trigger a rescan | ID3v2.3 + `update_to_v23()` + `TPE2` |
| album grouping | `TPE2` (AlbumArtist) + folder | yes | mandatory `TPE2`, canonical `Artist/Album/` folders |
| album track order | the **`TRCK` tag**, not the filename | yes | `walkman_album_normalize --fix-tags` rewrites `TRCK` |
| cover art | **embedded** APIC / FLAC-Picture only — Sony does **not** read `folder.jpg` | yes | `cover_art.normalize_bytes` → embed in place; ~40–50 % of files had none |
| `is_favorites` (the heart) | column on `tracks` in the private `media.db` behind a **non-exported** `PlayerMediaProvider` | **no** (`SecurityException`; `run-as` refused; no `su`) | UI-tap automation (`walkman_favplaylist_apply.py`); the star is a **toggle** (pre-check guards re-runs). Survives a DB rebuild (content-matched); a deleted file loses it |
| playlists | `playlists` table + `playlist_tracks` junction in `media.db` | **no** directly | `.m3u8` files in `Music/` that `MediaScannerService` imports on rescan (`walkman_playlist_import.py`) — break on any file move, regenerated every run |
| play counts / EQ presets / bookmarks | `media.db` | no | preserved by `ui_tap` refresh; wiped by `pm clear` |

Storage: two volumes — `/storage/emulated/0/Music` (internal, small, often near-full) and `/storage/<HEX-UUID>/Music` (SD card, ~219 GB). `free_space_check` must resolve the mount from `config.WRITE_STORAGE` (§7 Rev 14.9.2 patch 6).

Device platform: Android 9, toybox (**no `unzip`** — the ZIP-transfer proposal was rejected on this, §7 Rev 14.9.2), locked bootloader, `oem_unlock_allowed` never persisted (the cause of the internal-storage wipe, §7 Task 34).

## 4.3 Persistent state files (`state/`, gitignored)

`config.BASE_DIR / "x.json"` == `state/x.json`. Catalogued in Appendix C. The load-bearing ones:

| File | Written by | Purpose |
|---|---|---|
| `favorites_playlists_plan.json` | `cli_runner build-favorites-playlists-plan` | every Liked/playlist track resolved to its current device path — the input to M3U8 import, the favourites re-star, and **the pin** |
| `walkman_snapshot.json` / `walkman_tag_snapshot.json` | device scan / tag-snapshot refresh | full device inventory + per-file tag dump (used for offline analysis, dedup, completeness) |
| `walkman_audit_report.json` | `LibraryAuditor` | per-file audit outcome |
| `.deep_clean_progress.json` | deep-clean / `adb_delete` | resumable delete progress (shared by the MTP + ADB delete paths) |
| `sync_state.db` (SQLite) | `sync_state.py` | per-file / per-field audit status + priority score; WAL-checkpointed per batch (Rev 14.3) |
| `.dedup_log.json` / `.dedup_plan.json` | `walkman_dedup` | the report-mode plan and the structured plan |
| `genre_graph.json` | `genre_graph` rebuild | the persisted artist-to-artist genre graph |
| `genre_overrides.json` / `_ARTIST_GENRE_OVERRIDES` | manual + MK8 Bug 5 | hard genre overrides (PHABO→R&B, Boutross→Afrobeats, …) — bypass the waterfall |
| `artist_completeness_report.json` / `completeness_report.json` / `catalog_*` | `cli_runner artist-completeness-report` + filters | the per-artist album audit (also `outputs/reports/catalog_completeness.html`) |
| `<tool>_state.json` (14 of them) | each curation tool | resumable per-tool progress: `cover_fill_state`, `year_backfill_state`, `album_normalize_tagfix_state`, `duration_verify_state`, … |
| `restar_*.json` / `fav_upgrade_restar.json` / `mislabel_restar.json` | tools that move/delete favourited files | the queue of stars to re-apply after the next DB rescan |
| `mislabel_redownload_pending.json` | `duration_verify_categorize --write-pending`, manual findings | wrong-content files to delete-then-refetch |
| `internal_music_manifest.json` | spiral post-run | lets the next run detect an internal-storage wipe |
| `deferred_transfers.jsonl` | `deferred_transfers` | > 100 MB files the user must move by hand |
| `spotifytuner_graph.json` | MK36 | the codebase architecture graph (companion artifact) |
| `mk35_default_policy.json` / `mk37_2_architecture.json` | MK35/MK37.2 | the declarative policy document + architecture manifest |
| `.mk34_audit.jsonl` | MK34 engine | append-only reconciliation audit-event log (safe to rotate; `mk34_replay.py` reads it) |

## 4.4 Caches

| Cache | Location | TTL / invalidation | Notes |
|---|---|---|---|
| genre cache | `.genre_cache.json` (`config.GENRE_CACHE_FILE`) | `_should_refetch`; `purge-genre-cache` CLI (added §7 Issue 2) | **100 % of rows carry `source="phase1"`** — the `_source` field is dead, so the graph builder trusts none of them (§9 G7b) |
| artist genre cache | in-memory `_ARTIST_GENRE_CACHE` | session only (mappings drift over an artist's career) | Rev 14.9.6 A1; negative results cached, network errors not |
| Spotify metadata cache | `.spotify_metadata_cache.json` | mtime-based | stale-looking is usually fine (metadata for known catalog, not auth) |
| TIDAL session | `.tidal_session.json` | `session.check_login()` silently refreshes via `refresh_token` | looked "5 months expired" but works; now persisted after silent refresh too (2026-08-22) |
| TIDAL album cache | `.tidal_album_cache.json` | mtime | low-stakes |
| device library cache | `%TEMP%/.walkman_device_lib_cache.json` | loaded only on a 0-file scan | MK8 Bug 2 — a USB glitch returning 0 files was triggering a full re-transfer |
| free-space cache | in-memory, per-storage | 30 s (`STORAGE_FREE_SPACE_CACHE_SECONDS`); `invalidate_free_space_cache()` | so a 200-file push doesn't fire 200 `df` round-trips |
| device index | in-memory `DeviceIndex` | session; mutated as transfers happen | Rev 14.9 Stage C |

## 4.5 Inter-process communication

- **GUI → tool subprocess**: `subprocess.Popen([python, "src/cli_runner.py", "run-tool", "<script.py>", *flags], cwd=SRC_DIR)`; child stdout streamed line-by-line into the GUI log pane; `self._cancel` checked between lines. Rationale in §3.2.
- **GUI ↔ CLI-mode viewer**: `main._run_cli_mode` opens a secondary window bound to a child process's stdout (used by the standalone curation-stage buttons).
- **subprocess env**: must be `{**os.environ, "MSYS_NO_PATHCONV": "1"}` — passing `env={"MSYS_NO_PATHCONV": "1"}` alone replaces the whole environment and breaks `adb` (§7 MK13 favourites).
- **WPD scan isolation**: `wpd_transfer.py` spawns a `--scan-worker` child with a quiet-timeout + max-duration dual guard; the parent OS-kills it on breach (§7 Task 4).
- **subprocess text decoding**: every `subprocess.run` capturing `adb`/`tiddl`/`streamrip` output passes `encoding="utf-8", errors="replace"` — the platform-default cp1252 decoder crashed the run on non-Latin filenames (§7 Rev 14.9.6 U1).

## 4.6 Schemas

- **MK34 Reconciliation Schema v34.0** — `SourceRef → RawRecord → NormalizedTrack{FieldProvenance} → FieldConflict[] → ReconciliationDecision{explanation} → AuditEvent[]`. Deterministic: same input bundle + same rule set + same source priority = same output (`mk34_replay.py --drift-check`). Event UUIDs and timestamps are wall-clock and not deterministic.
- **`config.AUTHORITY_POLICY`** (MK32 N1) — frozen dict, one row per external source: `{bypass_requires_corroboration, allows_auto_write, max_age_days}`. Adding Bandcamp etc. is a one-row change; the audit gate reads it at runtime.
- **`config.SourceType` enum** (MK34) — the source taxonomy; extended alongside `AUTHORITY_POLICY` and `_PROVIDER_BUCKETS` (MK33 O2 token buckets: Last.fm 10/min, …).
- **`PolicyDocument`** (MK35) — declarative rules loaded from JSON (`mk35_default_policy.json`); `STRATEGY_HANDLERS` dispatch table; unknown strategies / bad rule ordering rejected at load.
- **M3U8 line format** — `<parts[1:]>/<filename>` (drop the leading `Music`), forward slashes, relative to the `.m3u8`'s own location in `Music/`.
- **favourites/playlists plan** — `favorites_playlists_plan.json`: `{playlists: [{name, tracks: [{artist, title, path}]}], favorites: [{artist, title, path}]}`.

## 4.7 The config surface

`config.py` is one flat namespace (~1,540 lines, 67 `# ---` dividers, ~23 boolean `*_ENABLED` flags — the sprawl is real and named as debt, 2026-07-30). The flags that change behaviour most:

| Flag | Default | Effect |
|---|---|---|
| `SPIRAL_ENABLED` | `True` | main buttons run `SpiralOrchestrator`; `False` → legacy `WalkmanSyncAgent` waterfall |
| `OFFLINE_MODE` | `False` | build `track_map` from the local export, skip all Spotify API auth (Rev 14.9.5) |
| `USE_ADB` | `True` (Rev 13) | ADB primary; older docs show `False` |
| `ADB_WIFI_ENABLED` | `True` (2026-08-19) | ADB-over-WiFi fallback at `192.168.68.63:5555` |
| `LOCALSEND_ENABLED` | `False` | LocalSend first-try for internal writes — **keep off, non-functional** |
| `DEDUP_MODE` | `"report"` (installed default) / `"active"` (this install) | report = plan only; active = execute; off = skip |
| `DEDUP_PRE_SYNC` / `DEDUP_PRE_REORGANIZE` | `True` | hard dedup before sync; soft dedup before reorganize |
| `AUDIT_AFTER_SYNC` | GUI checkbox | run Stage 8 audit at end of sync |
| `AUDIT_FOLDER_MODE` | `False` | whole-folder audit units instead of per-file |
| `PROMOTE_ENABLED` | `False` | `walkman_promote` execute (4 more gates on top) |
| `ALBUM_COMPLETENESS_ENABLED` | `True` | album-completion fill |
| `ALBUM_COMPLETE_MIN_LIKED` | `3` | min liked tracks for an artist to qualify for absent-album fill |
| `GENRE_CONSOLIDATION_ENABLED` / `GENRE_ARTIST_FALLBACK_ENABLED` | `True` | album-mode then artist-mode genre unification (Rev 14.9.5) |
| `GENRE_ALBUM_MIN_VOTES` | `2` | specific-genre votes before album-mode commits |
| `GENRE_ARTIST_MIN_TRACKS` | `3` | below this, an artist's modal genre is not trusted → tier-3 graph (MK17 M2) |
| `MK38_0_ALLOW_SEMANTIC_WRITES` | unset | one of the 3 ANDs to unlock the freeze |
| `VERIFY_TRANSFERS_ENABLED` / `SCRUB_ENABLED` / `DEVICE_INDEX_ENABLED` / `FREE_SPACE_CHECK_ENABLED` | `True` | the Rev 14.9 self-heal stack — each fails soft independently |
| `FREE_SPACE_SAFETY_MARGIN` | `1.3` | estimated-bytes multiplier for the CRITICAL space warning |
| `MAX_MTP_FILE_SIZE_MB` | `100` | above this → `deferred_transfers.txt` |
| `WRITE_STORAGE` / `BULK_BACKEND` / `AUDIT_BACKEND` | `"SD card"` / `adb` / `com` | routing targets — **the GUI must not clobber `WRITE_STORAGE`** (Rev 14.9.1 F1) |
| `WALKMAN_DB_REFRESH_MODE` | `"ui_tap"` | `ui_tap` (safe) / `pm_clear` (wipes favourites) / `off` |
| `PROVIDER_TIMEOUTS` (dict) | per-provider | Rev 14.6 adaptive timeouts (was flat 180 s) |

---

# 5. Software Functionality

## 5.1 Core capabilities

1. **Spotify → device sync** — live (OAuth) or fully offline (Account Data export).
2. **Missing-track download** from a free-source waterfall, lossless-preferred, with per-provider adaptive timeouts and circuit breakers.
3. **Hardware-correct tagging** — ID3v2.3, `TPE2`, baseline-JPEG art, features-in-title, NFC-normalised text, smart title-casing of SHOUTING yt-dlp titles.
4. **Genre resolution** — an 8-stage waterfall + a confidence-gated graph-inference layer + album/artist consolidation + a call-site freeze on inference writes.
5. **Verified transfer** over ADB or COM, with size/hash post-verify and safe-overwrite (a failed push never destroys the original).
6. **Playlist reconstruction** as `.m3u8` (scanner-imported) and **favourites re-application** by UI automation.
7. **On-device audit** — re-read every file, rewrite drifted tags, backfill covers and years.
8. **Library curation** — merge split albums, de-duplicate, fix scrambled track-order tags, rebalance storage, fill catalog gaps for followed artists (ranked by engagement).
9. **Unattended-run resilience** — Windows-Update detection, GDI-handle throttling, dialog auto-dismiss, per-batch checkpointing, resumable tools.
10. **Operator tooling** — ~93 GUI buttons, a CLI (`cli_runner.py`), standalone diagnostics.

## 5.2 The sync pipeline — stage by stage

### 5.2.1 Spiral `full` (what `▶ START SYNC` runs)

| # | Stage | Module | What it does |
|---|---|---|---|
| — | canary | `spiral_orchestrator._canary` | ADB probe; abort the run cleanly if the device is unreachable |
| — | genre graph build | `_build_graph` | after Rev 1, build `genre_graph` from confident cache entries (runs regardless of Rev 1 cohort — §7 Task 3) |
| 1 | `dedup_hard` | `walkman_dedup.prune_before_sync` | hard-delete zero-length + inferior-format duplicates (frees space) — gated on `_dry_run` since 2026-08-22 |
| 2 | `dedup_soft` | `walkman_dedup` | soft-delete inferior-metadata duplicates to `.deleted/` |
| 3 | `completeness` (Rev 1 only) | `album_completeness.run_completeness_pass` | build the a/b/c album-completion set, ranked by `rank_followed_artists()` (liked engagement), inject as `__completeness_fill__` |
| 4 | `download` (cohort-filtered per rev) | `downloader.run_downloads` | the provider waterfall for this revolution's cohort |
| 5 | `transfer` | `mtp_transfer` dispatcher | push files, verify each by size (`_verify_remote_size`) |
| 6 | `tag` | `genre_client` + `id3_helpers` + mediator | enrich + write ID3v2.3 tags |
| 7 | `audit` | `LibraryAuditor.run` | re-read device files, rewrite drift (see §5.4) |
| 8 | `reorganize` (once, post-revolutions) | `walkman_reorganize.reorganize_device` | canonical `Artist/Album/` moves — **no favourites pin (§9 G5)** |
| 9 | `catalog_scoped` | `catalog_fill_scoped.py` (`--top=60 --max-queue 1500`) | download tracks missing from followed artists' albums (absent + partial), fuzzy device re-check |
| 10 | `duration_verify` | `duration_verify.py sweep --fresh` | header-only local-vs-Deezer duration per `(artist,album)` group (~3,800 groups, hours, resumable); feeds `mislabel_fix` |
| 11 | `mislabel_fix` | `mislabel_redownload.py` | delete-then-refetch wrong-content files from `mislabel_redownload_pending.json` |
| 12 | `desplinter` | `walkman_desplinter.py` | collapse `Music/<Album>` + `Music/<Artist>/<Album>` + `Music/Music/<Album>` → one canonical folder (filename-keyed `adb mv`) |
| 13 | `deluxe_merge` | `walkman_deluxe_merge.py` | merge `Album` + `Album (Deluxe/Extended/Expanded)`, renumber against the most-complete Deezer edition |
| 14 | `fav_upgrade` | `walkman_fav_upgrade.py` | clear duplicate pairs inside favourited albums (plain dedup skips them); delete the inferior, queue a re-star |
| 15 | `covers` | `walkman_cover_fill.py` | embed one Deezer `cover_big` per album into files with no embedded art (~47 % of the library) — in place |
| 16 | `year_backfill` | `walkman_year_backfill.py` | write the 4-digit release year (`TDRC`/`date`) from one Deezer `/album` lookup per album — in place, resumable |
| 17 | `storage_rebalance` | `walkman_storage_rebalance.py` | move whole album folders SD↔internal toward a capacity-proportional split; on-device `cp`+verify+`rm`, rollback on verify fail; breaks M3U8 lines until favsync |
| 18 | `album_normalize` (`--exhaustive`) | `walkman_album_normalize.py` | per-album dedup + canonical renumber; `--fix-tags` rewrites the `TRCK` tag (what the player orders by); `--exhaustive` checks every folder, not just filename-flagged ones (the "IGOR out of order" class) |
| 19 | `favsync` | `cli_runner build-favorites-playlists-plan` → `walkman_playlist_import.py` | rebuild the plan, rewrite all `.m3u8`; **WARN the operator to trigger a device rescan + re-star manually** (§9 G3) |

End-to-end estimate: 15–20 h+, fully resumable.

### 5.2.2 Legacy 9 stages (`⚡ FULL PIPELINE` — `README.md` §7)

Stage 0 Download → Stage 1 Spotify Fetch → Stage 2 Genre & Year → Stage 3 Device Scan → Stage 4 Match → Stage 5 Tag → Stage 6 Transfer → Stage 7 Playlists (incl. `smart_playlists()` from streaming history — **not in the spiral**) → Stage 8 Audit. Wrapped by `_full_pipeline_thread` in a pre-sync hard dedup / sync / pre-reorg soft dedup / reorganize / post-reorg audit / DB-refresh shell.

## 5.3 The curation pipeline (`🧹 CURATE LIBRARY` — spiral `curate`)

`_STAGE_MATRIX["curate"]` = `catalog_scoped → duration_verify → mislabel_fix → desplinter → deluxe_merge → dedup_soft → fav_upgrade → covers → year_backfill → storage_rebalance → [covers2 → desplinter → deluxe_merge → album_normalize --exhaustive → final dedup] → favsync`. No Spotify download-planning cohort. Honours the Reorganise-screen Dry-run checkbox. Canary probes ADB first.

## 5.4 The audit subsystem (`audit.py` / `LibraryAuditor`)

Reads **every** audio file on the device (not just this run's transfers), checks all tags against fresh lookups, rewrites anything wrong, embeds missing cover art, infers missing track numbers from filenames via AI. State in `sync_state.db` (per-file/field priority — failed files re-queued first). Four folder-restructuring passes run post-batch — **all four now honour the favourites pin** (§7 MK13 audit incident). `_consolidate_duplicate_folders` groups by last-path-component only and can still merge two same-titled albums by different artists (§9 G7c) — which is why `curate` uses `walkman_desplinter` (filename-keyed) instead of a full audit for de-splintering.

Dry-run: was structurally broken for all spiral runs until 2026-08-22; `audit` mode's own real-write paths were ungated until Task 27 (2 real-write incidents, §7).

## 5.5 The download subsystem (`downloader.py`)

Provider waterfall: `tidaldl → tidaldl_url → qqdl → monochrome → tiddl → spotiflac → streamrip → ytdlp → spotdl`. Per-provider adaptive timeout (`PROVIDER_TIMEOUTS`, scaled by track length); per-provider circuit breaker (15 consecutive failures → disabled for the session); album-wise download when ≥ 3 tracks missing from one album. `_tag_file()` returns `Path` (the m4a→mp3 conversion moves the file — §7 Rev 14.9.2 patch 3). `_safe(name, 60)` truncates path components and paren-balances after truncation (§7 Rev 14.9.7 P2). Ceiling: ~1,659 tracks per 6 h session with a fresh TIDAL token — a **catalog-coverage** limit (region rights), not efficiency; unmovable without a paid provider (declined). As of 2026-09-03 **yt-dlp is the most reliable working source**; streamrip needs a Deezer ARL; monochrome is infeasible from Python (Cloudflare Turnstile).

## 5.6 The genre subsystem

- **Waterfall** (`genre_client.enrich_metadata`): `_ARTIST_GENRE_OVERRIDES` → `.genre_cache.json` → Last.fm → TIDAL → Discogs → MusicBrainz → `genre_graph` → AI (`_claude_genre_fallback`: Gemini direct, then `ai_helper.call_ai` Groq waterfall — Rev 14.9.6 A2). `_google_genre` with a session artist-cache sits in the middle.
- **Graph** (`genre_graph.py`): confidence-gated weighted voting (only artists with ≥ `GENRE_ARTIST_MIN_TRACKS` and a non-broad modal genre vote), purity-weighted playlist edges with oversized-playlist sampling (fixes LOG_17), a starvation fallback that seeds weak edges from the cache. **Effectively `off` every run** because 100 % of cache rows are `source="phase1"` and `_build_graph` trusts none of them (§9 G7b) — so the starvation fallback dominates, which is the genre-bleed mechanism (an unrelated artist gets the library-dominant genre when no strong signal exists).
- **Consolidation** (`_consolidate_album_genres`, `walkman_sync.py`): album-mode → artist-mode → graph-propagation, two-tier (Rev 14.9.5). Narrowed `_BROAD_GENRES` to `{"", "unknown", "world", "world music", "various"}` so Hip-Hop/R&B/Pop are legitimate album answers. **Short-circuits under the MK38.0 freeze** — confirmed live in `sync_log.txt` ("SKIPPED — semantic write freeze active"). The read-only `preview-genre-consolidation` CLI shows what it *would* write.
- **Corruption history**: the "everything became Afrobeats" incident (LOG_17) → MK38.0; the 2026-09-02 event (1,797 SD files rewritten by an 8 h audit; Adele "19" → 9× Afrobeats) → the starvation-fallback gate (Phase A).

## 5.7 Playlists & favourites — the no-root solution

- **Playlists**: `walkman_playlist_import.py` reads `favorites_playlists_plan.json`, writes one sanitised `.m3u8` per playlist to `Music/` on the SD card; `MediaScannerService` imports a well-formed one on rescan. (The scanner never found one for months because `adb_transfer.write_text_file_to_device` had a folder-vs-file contract bug — it was creating a *directory* named `<playlist>.m3u8/`, since ≈2026-04-30.) All ~33 import with exact track-count match.
- **Favourites**: `walkman_favplaylist_apply.py` — `adb shell input tap` + `uiautomator dump`, no root. Per track: type the title into the Library search box → tap the "song titles" chip → dump rows → match `(artist, title)` → tap the row → the star toggle is a **fixed tap at (648, 848)**. The star is a **toggle** — a naive re-run un-favourites, so there is a check-before-tap and per-item checkpointing. A tier-2 fuzzy matcher was added (`_norm_fuzzy`, `SequenceMatcher ≥ 0.90`) plus multi-variant search queries; **artist overlap stays mandatory** — that is the guard against the real wrong-artist bug (Steve Lacy "Only If" was starring Janet Jackson "If"). ~2,007 / 2,270 favourites resolvable, ~2,850 / 3,214 playlist tracks after the last full pass.
- **The recovery recipe** (after any pass that moves/deletes device files): rebuild the plan → rewrite all M3U8 → trigger one "Update database" rescan → re-star deleted-file favourites only (moved files keep their star, content-matched).

## 5.8 The GUI (`main.py`, ~93 buttons)

- **Action buttons**: `▶ START SYNC`, `⬇ DOWNLOAD ONLY`, `🔍 AUDIT ONLY`, `🔀 REORGANISE`, `🧹 CURATE LIBRARY`, `⚡ FULL PIPELINE`, `■ CANCEL` (stops after the current track, never mid-file), `Detect` (advisory — reads device storage names, never overwrites config since Rev 14.9.1).
- **Stats bar**: Downloaded / Copied / Updated / Skipped / Missing / Audited / Changed / Errors. **Reads 0/0/0 for the whole run on spiral modes** — one blocking `orch.run()` call, one refresh at the end (§9 G7a).
- **Log pane**: colour-coded (teal success / amber warning / red error), search + level filter, error/warning analyser.
- **Tools panel (~80 buttons)**: genre-cache ops · Spotify/TIDAL cache + token clear · log viewers + "Analyse log" + export · MediaStore rescan · free space · list device audio · ADB devices / driver diagnostic / reset pairing / MediaStore-DB query / interactive shell · Restart Explorer · WiFi-ADB enable/connect/disconnect · Check LocalSend · Purge `.deleted` · Scan for duplicates · Deep-clean dry-run/EXECUTE · **every curation stage as a dry-run + EXECUTE pair** (album order + dupes, duration cross-check, catalog-fill, mislabel, de-splinter, deluxe/base merge, storage rebalance, cover-fill, year backfill, favorited-copy upgrade, incompleteness scan, re-star favourites) · Preview genre consolidation / AcoustID / ListenBrainz · Merge splintered folders · Rebuild + Visualize genre graph · Check album completeness · Build + View favorites/playlists plan · JSON snapshot viewers · Refresh tag snapshot · Batch-rebuild config + run · Open project folder · Test AI providers · Show config · Edit API keys / audit settings · promotion plan build / execute / rollback.

`README.md` §6 documents 5 of these; §88 and Part XII §95 are the current lists. Every stage is reachable both from the pipeline and as a standalone button.

## 5.9 Operator tooling / CLI

| Command | Purpose |
|---|---|
| `python run.py` | launch the GUI |
| `python src/cli_runner.py <mode>` | `full` / `download` / `audit` / `reorganize` / `curate` (`--dry-run`) |
| `python src/cli_runner.py run-tool <script.py> [flags]` | run one curation tool (subprocess, `cwd=src/`) |
| `python src/cli_runner.py artist-completeness-report [--top=N]` | rebuild the followed-artist album audit |
| `python src/cli_runner.py build-favorites-playlists-plan` | resolve every Liked/playlist track to its current device path |
| `python src/cli_runner.py purge-genre-cache [artist]` | dry-run by default, gated through the mediator |
| `python src/cli_runner.py merge-splintered-folders` | groups by normalised `(artist, album-prefix)`, transactional move + dedup |
| `python src/preflight_check.py` | environment verification (deps, ADB, Walkman pkg, Windows-Update pending, stale temp, battery, disk, config) — colour-coded exit codes |
| `python src/transport_selftest.py` | 4 B / 4 KB / 4 MB / 40 MB test push per transport, timed |
| `python src/walkman_inspect.py --stuck / --clear <relpath> --reason <…>` | inspect / requeue a file stuck in the audit priority queue |
| `python src/walkman_album_normalize.py --execute --exhaustive` | the standalone "fix album order + dupes" run |
| `py-spy dump --pid <pid>` | is a hung-looking Python process actually hung? (read-only, safe) |

---

# 6. Version history

## 6.1 Numbering schemes (read this first)

The project's version labels are **not one linear counter**. Four schemes coexist:

1. **Rev N / Rev 14.x** — the original counter. Rev 1 → Rev 14, then a long `Rev 14.1 … 14.9.8` hotfix series. **`Rev 14.9.8` is also called `MK17`.** The GUI window title uses this scheme and lags reality (currently reads "Rev 14.9.11").
2. **MK8 Patch Notes** — a 7-bug LOG_17/LOG_17_2 fix set that sits between the Rev history and Part II.
3. **MK26 → MK33** (README Part II) — the "Adversarial CTO Era". This is the `walkman_sdd_MK15 … MK22` document line **renumbered**. 8 iterations, 62 patches.
4. **MK34 → MK39.1** (Parts III–VI) — Reconciliation Engine → Trust/Capability → Distributed-Systems → Semantic Containment.
5. **MK11 / MK12** (Part VII) — the "Operational Hardening Era", 2026-07-12 → 2026-07-17. Numerically *lower* than MK13+ but chronologically *later* than MK39. It is the Council-of-Three review era. Tasks 1–29 live here.
6. **MK13** (Part IX) — the "Library Curation Era", 2026-08-29 → 2026-09-06. Tasks 30–35.
7. **Parts X / XI / XII** — narrative-only, no MK number: curation hardening (Tasks 36–38), the `src/` reorg + git (2026-09-08), and the feature-gap reconciliation (2026-09-09, this document's §9).

The eras below are chronological by *when the work happened*, which for schemes 3–7 means: MK26–33, MK34, MK35, MK36, MK37–39.1, then MK11/12, then MK13, then X/XI/XII.

## 6.2 Era I — Hardware Reality (Rev 1 → Rev 14)

Every revision was driven by a specific hardware or platform failure.

| Rev | Driver | What shipped |
|---|---|---|
| **1** | manual CSV was unscalable | a tag writer: read a CSV shopping list, write tags to matching local files, stop. No Spotify, no transfer, no genre. |
| **2** | **ZX500 silently ignores ID3v2.4** (fields blank, no error) | `audio.save(v2_version=3)` on every MP3 write — "the most critical design constraint in the project". Plus: the two-pass fuzzy match (Pass 1 exact-normalised; Pass 2 relaxed title + artist-word overlap), mandatory `TPE2` AlbumArtist (the Walkman groups albums by it), FAT32 filename sanitisation (`\ / : * ? " < > \|`). |
| **3** | manual token juggling | Spotify auth + auto playlist/track fetch. Genre pulled from `/v1/artists` — which works only under a briefly-granted extended access; in normal Development Mode it returns **403 on every request** (latent until Rev 6). |
| **4** | saved songs weren't synced | `spotipy` OAuth 2.0 (browser login, cached token); Liked Songs as a source; `POPM`/`RATING` written at max value for Liked Songs (a cross-player "was liked" marker — does not drive the Walkman's hearts, which are in an unreachable SQLite DB). |
| **5** | no automatic transfer | `Shell.Application` COM transfer. **Discovered `CopyHere()` is asynchronous** → a 0.5 s poll loop, 30 s timeout. **Discovered two concurrent `CopyHere` crash the MTP stack** → strict one-at-a-time queue. Added the Tk GUI (Start / Cancel / scrolling log; Cancel stops after the current track). |
| **6** | 100 % of "Folder not found" failures + the genre 403 | **`WALKMAN_STORAGE = "Memory Card"` was a string that never existed** — the ZX500 exposes only `"Internal shared storage"` and `"SD card"`. Fixed default + a Detect button. `genre_client.py` created with the Last.fm → MusicBrainz → Deezer → Discogs waterfall. `FEATURE_ARTISTS_IN_TITLE=True` (stop per-combination artist splintering). `disc_number` tag, colour log, storage dropdown. |
| **7** | still needed files downloaded by hand | Stage 0: auto-download via SpotiFLAC + TIDAL. Album-wise download (≥ 3 missing from an album → fetch the whole album). `ffmpeg` dependency (TIDAL sometimes delivers `.m4a`), with a startup check. |
| **8** | COM's accumulated problems (async poll, non-ASCII source paths silently abort, threading fragility) | `adb_transfer.py` — the ADB backend. `mtp_transfer.py` refactored into **the dispatcher** (ADB first, COM fallback). `USE_ADB=False` shipped default (proving period). |
| **9** | false-positive "already present" skips ("Intro" on one album made every "Intro" look present) | `device_library.py` — replaced the flat title set with a structured `(norm_artist, norm_album) → {titles}` index. Recovered dozens of erroneously-skipped tracks per sync. |
| **10** | old files on the device had wrong/missing tags, no way to fix without re-transfer | `audit.py` — read every device file, check every tag, rewrite what's wrong, state in `.audit_state.json`. `walkman_reorganize.py` — move junk-foldered files into `Music/Artist/Album/`. |
| **11** | databases don't have everything | `ai_helper.py` (Gemini → DeepSeek, 5 s timeout thread) for track/disc numbers and junk-tag inference. `GENRE_WORKERS` → 50 (Last.fm 429 ceiling). F15-keypress-every-4-min sleep prevention (also resets the device sleep timer). Album-download tuning flags. |
| **12** | side-functions were only reachable by editing config | the Tools sidebar. In-GUI log viewer with search/level filter (a full sync = 15–30 k lines, no `grep` on Windows). The error/warning analyser (grouped summary — "17× 429, 3× MediaScan timeout, 1× MTP stall") — "the single highest-leverage addition for diagnosing stuck runs". Per-artist genre cache purge. |
| **13** | tag fixes weren't visible until unplug | `USE_ADB` → `True` (ADB is 10–30× faster for bulk). `am broadcast MEDIA_SCANNER_SCAN_FILE` after every copy. `dialog_watcher.py` daemon (250 ms poll, 3 backends: pywinauto UIA → ctypes EnumWindows → Enter-key; consecutive-error abort). `AUDIT_FOLDER_MODE`. |
| **14** | newly-synced files *still* showed blank metadata in the Sony Music app only | see §7 (four hypotheses). Shipped `id3_helpers.py` (the v2.4→v2.3 downgrade — 1,417 files fixed in one real run), `walkman_app_refresh.py` (the Sony app has its own DB), `cover_art.py` (baseline-JPEG normaliser), the scan-retry ladder, `preflight.py`, workload-aware routing, dialog-burst failover, `sync_state.py` (SQLite per-file/field priority DB), end-of-session DB-refresh wiring. |

## 6.3 Era II — Log-Driven Hardening (Rev 14.1 → Rev 14.9.8 / MK17)

Each sub-revision is a response to one numbered production log. See §7 for the incident detail; this is the shipped-content index.

| Rev | Log | Shipped |
|---|---|---|
| **14.1** | LOG-9 | reorganise thread got the Rev 14 lifecycle hooks; every hook self-announces; `_ps_exe` `NameError` moved to module scope; explicit `workload="bulk"` at reorganise entry. |
| **14.2** | user screenshot | **`dialog_watcher.start()` had never been called since Rev 13** — now called in `WalkmanSyncApp.__init__`. Win11 Fluent-shell dialogs render actions as XAML hyperlinks (only "Cancel" is a real Button) → try `Hyperlink → Text → Button`; a Cancel-safety denylist ("cancel/skip/don't/close"); Tab+Space nav for Fluent. **pywinauto now effectively mandatory on Win11.** |
| **14.3** | "computer shut down mid-sync" | it didn't — `Get-WinEvent ID=41` showed no shutdown; three `TrustedInstaller` restarts in 6 min (Windows Update). `session_guard.py` — pending-restart registry check (advisory), stale audit-temp-dir sweep, `PRAGMA wal_checkpoint(TRUNCATE)` per audit batch (cost of a mid-run reboot: one batch ≈ 3 min). Companion `preflight_check.py`. |
| **14.4** | user: "space issue + preemptively delete flawed dupes" | `walkman_dedup.py` rewritten: zero-length/corrupt (< 10 KB, hard-delete pre-sync), inferior-metadata (soft-delete to `.deleted/`, ≥ 2-point completeness gap), canonical `(artist, album, title)` matching with an AI same-track resolver for title-only matches. Two delete modes, three run modes (`report` default). `STORAGE_ROUTING_VERBOSE`. |
| **14.5** | mid-sync screenshot: `Tk_GetPixmap … Not enough memory resources` + `WinError 1450` | **`WinError 1450` is GDI-handle exhaustion, not disk space.** Stage-0 subprocess trees leak handles one at a time under failure. `resource_monitor.py` — daemon polling `GetGuiResources()`/`GetProcessHandleCount()` every 30 s, three tiers (warn 6000 / throttle 8000 with hysteresis / abort 9500). Zero overhead in the healthy case. Cannot reclaim a prior run's leaked handles (session-level — restart Windows). Also: GUI title finally bumped from "(Rev 12)". |
| **14.6** | LOG-10 (5 h 14 m → 83/2270, projected 118 h) | **six stacking pathologies.** Per-provider adaptive timeouts (`PROVIDER_TIMEOUTS`; was flat 180 s × 9). Provider circuit breaker (15 consecutive fails → disabled for the session; saves ~17 h of `tiddl` dead time on a 4 k run). streamrip 3-command retry → 1. UTF-8 stdout belt-and-suspenders. Robust `_exists()` (3-tier). Gemini 429 circuit breaker (20 consecutive). Post-scan ADB reconnect 3× retry. **MC: 4.33× mean speedup** across 90 cells. |
| **14.7** | LOG-11 (reorganize dry-run reporting lies) | `dialog_watcher` false-attribution bug (shared cancel flag → dedicated `_dw_abort_flag`). The duplicate-collision bug (48 queued renames → 12 targets; last-writer-wins, could lose a hi-res FLAC to a 192 k MP3). `walkman_promote.py` — dedup + orphan-folder relocation **before** reorganize, with a ZX500 format-priority ladder (hi-res FLAC > FLAC > ALAC > … > MP3 320 CBR > MP3 VBR > AAC …). 4-gate execute safety (`PROMOTE_ENABLED` + backup confirm + typed `EXECUTE` + a rollback journal written before any destructive op). |
| **14.8** | LOG-12 (12 h, 520/1707) | **the ADB contract bug**: `adb_transfer` expected `dest_parts` to include the filename; `mtp_transfer_com` treated it as folder-only. Aligned both on the COM contract (folder-only, filename from `src.name`). Per-worker `CopyHere` circuit breaker (3 consecutive timeouts). Silent-PowerShell-failure elevated to WARNING (revealed `pwsh` wasn't on PATH). `deferred_transfers.py` (> 100 MB → manual). `transport_selftest.py`. |
| **14.9** | LOG-13 (40/1707 in 2 h 22 m, 177/177 `stat failed … Not a directory`) | **file-blocking-folder corruption** (pre-14.8's broken contract had pushed content to paths that became files). `adb push` **exit 1 on a benign `No space left` warning while N files pushed** = success. Silent device-out-of-space. Hybrid fix — Stage A diagnostic fidelity (`_parse_adb_push_output`, `_verify_remote_size`), Stage B self-heal (`sync_planner.build_sync_plan`, `device_scrub.scrub_device`, `_attempt_push_with_recovery`, `free_space_check`), Stage C efficiency (`device_index.py` — one `find -maxdepth 3` per session; kills the 233 COM folder-creation timeouts), Stage D observability. 33 unit tests. |
| **14.9.1** | LOG-13 Run 2 ("our instrumentation is lying to us") | the correct CRITICAL free-space warning was ignored because of **three bugs in the volume-choosing code**: F1 `main._detect_storage` clobbered `config.WRITE_STORAGE` on every Detect/startup → Detect made advisory; F2 `_pick_storage_for_file` returned primary on a `-1` (unknown) query → inverted to prefer measured-healthy fallback; the NoneType bug (`result.stdout.strip()` when a killed subprocess returns `stdout=None`) → `(result.stdout or "")`. **MC: refreshing the TIDAL token was worth 40× any code change** → a `CRITICAL [TIDAL/auth]` startup check. Robust `_find_ffmpeg()`. |
| **14.9.2** | LOG-14 (transport finally reliable → upstream/downstream failures surface) | 7 patches. Empty-playlists (key-presence vs content check → `track_map.get()` truthy). **African Giant genre splintering** → `_consolidate_album_genres` at end of Stage 2 (modal specific genre per `(album_artist, album)`). m4a→mp3 path handoff (`_tag_file` now returns `Path`; both call sites capture it). Device-index diagnostics. "1 MB available" phantom (was querying `/storage/emulated`, not the SD card). Silent audit no-op (`Device files to audit: 0` — enumeration failed; retry + CRITICAL on a silent zero). MetaKey invalidation on genre rewrite. **ZIP-transfer proposal rejected** (toybox has no `unzip`; the source doc's claim was fabricated). |
| **14.9.3** | LOG-15 (log says success, device says broken) | hardcoded `track_number="1"` in the local-data fallback path → every rescued track numbered 01 → visual album splintering. Plus title-cleaning and cover-fallback fixes. |
| **14.9.4** | — | labeling-correctness pass: title cleaning (D5, +800 correctly-labeled tracks in MC), NFC normalisation, unified `album_artist` string (D6), dual-floor space probe (D1), mid-run space check (D2). MC quality 4362 → 4769. **`ALL (D1-D6)` caused a false-halt cascade** — shipped D5+D6 only. |
| **14.9.5** | user: "rely only on the local Spotify export" + "consistent album genre" | **`OFFLINE_MODE`** — `spotify_local_data` promoted from fallback to primary; `fetch_and_build_offline()` returns the same 3-tuple, no network. Two-tier genre consolidation (album-mode → artist-mode fallback); `_BROAD_GENRES` narrowed to the genuinely-uninformative five (fixes the Rev 14.9.2 over-correction that forced Hip-Hop albums to an outlier "Cloud Rap"). `GENRE_ALBUM_MIN_VOTES=2`. 132 tests. |
| **14.9.6** | LOG_16 | U1 UTF-8 subprocess decoding (a `charmap` `UnicodeDecodeError` in `adb shell find` had been disabling the index for whole runs). A1 session artist-genre cache (186 of 611 Google scrapes were duplicates — "LO-FI BEATS" scraped 22×). A2 **Groq fallback** for Phase 4 when the Gemini breaker trips (~90 s in) — recovers ~544 tracks/run. R2 smart title-case engine (AP/Chicago rules; `KIDS SEE GHOSTS` → `Kids See Ghosts`, but `AC/DC` and `MGMT` untouched). MC 9 → 714. |
| **14.9.7** | LOG_16_1 (full 13 h view of the same run) | **P1 tag-write retry** — 600 `[Errno 13] Permission denied` / 71 `WinError 32` over 13 h (~13 % of transfers), Windows Defender briefly locking freshly-written temp files → the root cause of "incorrectly labeled" tracks. Retry 50/200/800 ms. O1 audit's stray `api.spotify.com/v1/me/tracks` call in `OFFLINE_MODE` (`403`). P2 `_safe` paren-balance after truncation (MAX_PATH failures). P3 ADB `daemon not running` self-heal (`kill-server`/`start-server`/retry). MC −618 → −90. |
| **14.9.8 (MK17)** | operator direction, Apr 30 | **Part A P1–P5**: tag-write copy-to-owned-temp-then-atomic-replace fallback; router both-unknown degraded-mode (one recovery, then log once); device-index 3-attempt self-heal + shallow fallback; COM verification parity (`_verify_com_copy` + delete-on-mismatch); run-level 3-tier health verdict (CLEAN / WARNINGS / ATTENTION REQUIRED). **Part B M1–M7**: `downloads_ingest.py` (scan `~/Downloads` one level, fuzzy-match to library, match-only — never move unmatched files); sparse-artist genre guard (`GENRE_ARTIST_MIN_TRACKS`, "nothing by Alfa Kat should be in Abstract Hip-Hop"); cross-format dedup ("Gongo Aso downloaded 3× — 2 mp3 + 1 aac"); album completeness ("WE ALSO WANNA MAKE SURE WE HAVE COMPLETE ALBUMS ALWAYS"). |

**MK8 Patch Notes** (LOG_17 / LOG_17_2 — sits between the Rev series and Part II): 7 bugs. (1) cross-playlist duplicate transfers (`seen_dedup` reset per playlist → 153 exact dupes, 244 track-number collisions) → `_global_transfer_seen` before the playlist loop. (2) device scan 0 → full re-transfer → persistent JSON cache loaded on a 0-scan. (3) wrong track numbers → sequential allocator stamps `track_number_is_estimated=True` + a unification pass. (4) cover art missing on 3,277/3,307 folders → `_embed_cover_for_track` in the copy path, not just for fresh downloads. (5) genre mislabeling on AI quota exhaustion → 20+ `_ARTIST_GENRE_OVERRIDES`. (6) 94 upload failures when PowerShell not on PATH → route through `mtp.copy_file_to_device` fallback chain. (7) Groq 403 log spam → `_MAX_BACKOFF_S` 30 → 3600 + a `_SESSION_DISABLED` set after 3 consecutive 401/403. `test_mk8_all_fixes.py` — 51 assertions, 15 k MC runs.

## 6.4 Era III — Adversarial CTO Maturity Arc (MK26 → MK33)

8 iterations, 62 patches. A senior-CTO persona read the codebase each round, found the next architectural weakness, and demanded a system-law fix rather than a patch. Arc: **scripts → fragile → structured → epistemic → systems architecture → operationally coherent → policy-governed → evidence-native foundation.** Full archive: `walkman_sdd_MK19.docx`.

| MK | CTO verdict | Key deliverables (markers in *italics*) |
|---|---|---|
| 26 | "patch pile / scripts" | 8 log-driven fixes: *INTERNAL_REDIRECT_ACTIVE*, *DEVICE_INVENTORY_IS_LIVE* (3× retry / 3 s backoff, fail-open), *RUN_ABORTED_POLICY* (`RunAbortPolicy` class), *DIALOG_STORM_ABORT* (dual threshold), dialog denylist + device-keyword check, *GRAPH_STARVED_FALLBACK_APPLIED* (graph warm-seed), K-Pop / UK Garage taxonomy. |
| 27 | "unstable architecture" | 10 structural: `_stage1_ok` gate (`ALLOW_CONTINUE_ON_STAGE_FAIL=False`), `_ensure_deleted_folder()`, `settling_delay_s=1.5` (Sony FUSE writes to RAM then flushes async — dedup was deleting un-settled files), `adb rm -f` before COM copy, "0 files = UNKNOWN not empty", `SAFE_DELETE_MODE`, `dedup_attempted`/`dedup_succeeded` split counters, `CopyHereCircuit` (3× size-0 → ADB), **`_MTP_DEDUP_LOCK`** serial lock, a `genre_client` `NameError` scope-shadow fix. |
| 28 | "partial formalization" | 3 epics: inference/cache separation; metakey redesign; the device-sync contract. |
| 29 | "epistemic separation begins" | 4 gaps: source-type discrimination; a truth resolver; lazy invalidation; a sync state machine. |
| 30 | "systems architecture emerging" | 4 findings: an evaluability field; `legacy_unknown`; sampling validation; a transition guard. |
| 31 | "operationally coherent distributed reconciliation engine" | 5 asymmetries: an authority field; reeval-zombie prevention; `contested_external`; an **intent log** (M4 — the basis for crash-safe resume); retryable-vs-manual classification. |
| 32 | "policy-governed system" | 5 edges: `AUTHORITY_POLICY` frozen dict (N1 — new source = one config row); jitter; conflict severity; heartbeat; an operator CLI. |
| 33 | "evidence-native foundation" | 5 governance: `POLICY_VERSION` + `decision_trace`; per-provider token buckets (O2 — Last.fm 10/min etc., no self-DDoS on an outage); `novel` severity (O3 — a new genre family isn't rejected); `owner_id` + lease (O4 — crash-safe intent ownership); `ResolvedView`. |

## 6.5 Era IV — The Reconciliation Engine (MK34)

CTO verdict on MK33: *"80 % engineering maturity, 20 % architectural mismatch — and that 20 % determines 100 % of observed failures. MK33 treats external side effects as deterministic state transitions. MTP/ADB/COM are eventually consistent at best."* Three failure classes active in production:

- **Class A — False Success**: `CopyHere` returns success, file size = 0.
- **Class B — State Divergence**: ADB sees 27,901 files; preload sees 0; same run, same device.
- **Class C — Silent Destructive**: Stage 0 deletes 3,646 files, Stage 1 fails, the system continues.

MK34 shipped: the typed reconciliation engine (Schema v34.0 — §4.6), the ADB-first observer (single canonical observe), a pure-function diff planner, a serial executor with content-hash verify, a hard-stop invariant gate (`gate_pre_execution()` — do not bypass; use `dry_run=True`), and `mk34_replay.py`. 5 epics, 14 tickets, 7 modules, backwards-compatible. Archive: `walkman_sdd_MK20.docx`.

## 6.6 Era V — Trust, Capability, Purity, Policy (MK35)

MK34 board verdict: architecture directionally correct, four risks — trust-model fragmentation (a single SHA path trusts a single device-side context); execution safety (the invariant gate is convention-based, bypassable by direct CLI); replay purity (`.mk34_audit.jsonl` is a trace, not a truth source); conflict resolution still semi-procedural (`_apply_rule` if/elif chain).

MK35 shipped: a formal **trust lattice** with quorum verification; **capability-locked execution** at module boundaries (5-min-TTL single-use tokens, `_CAPABILITY_REGISTRY` under `RLock`); deterministic **pure replay** against persisted input bundles; a declarative **policy DSL** (`PolicyDocument.from_json`, `STRATEGY_HANDLERS` dispatch table, load-time validation); and the start of stage-leak removal in three subsystems. 5 epics, 17 tickets, 4 modules. Archive: `walkman_sdd_MK21.docx`.

## 6.7 Era VI — Distributed-Systems Closure (MK36)

MK35 was the first the board called "architecturally credible" (Safety 7→9, Determinism 7→8.5, Bypass resistance 6.5→9, Trust semantics 5→8.5). Four distributed-systems concerns remained: trust *independence* (three strategies through the same ADB daemon aren't independent observations); capability persistence (process-local — breaks under replay workers / async executors); mathematical (not just operational) replay determinism; temporal coupling (state-oriented externally, temporally staged internally).

MK36 shipped: a **trust provenance graph** surfacing correlated-failure domains; a **SQLite durable capability store** (L1 in-memory + L2 SQLite, cross-process atomic via SQL transactions); a **runtime fingerprint** (python version, locale, …) in every persisted bundle so replay detects runtime drift; a four-event **transfer lifecycle** (`PRE_TRANSFER → TRANSFER_COMMITTED → …`) making temporal coupling explicit in the audit log; a content-addressable **snapshot lineage** (`ObservationLineage`, FIFO, `max_chain_length=1000`). 5 epics, 14 tickets, 5 modules. Archive: `walkman_sdd_MK22.docx`; graph in `spotifytuner_graph.json`.

## 6.8 Era VII — Semantic Containment & Sovereignty (MK37 → MK39.1)

Authoritative document: **`SDD_MK37_MK37_1_MK37_2.md`**. Summary:

- **MK37** — consolidated the bifurcated MK15/MK34/MK35/MK36 infrastructure into **one integration point: `mk37_wiring.py`**.
- **MK37.1** — closed four residual governance risks.
- **MK37.2** — fixed a capability-TTL endurance defect found in a real 9 h 45 m overnight run (the TTL expired mid-run).
- **The genre-contamination incident** — "everything became Afrobeats" (LOG_17): a graph built from the 2,271-track "Liked Songs" playlist created near-complete artist-to-artist edges, drowning real feature-collab signal; 776/805 sparse-artist genre "rescues" collapsed to "Afrobeats". This reframed the platform's risk posture from *governance* to *semantic integrity*.
- **MK38.0** — emergency hotfix: froze **all inference-sourced semantic writes at the call-site level**. `mk38_0_semantic_write_barrier.is_frozen()` defaults `True`, fails closed, 3-way-AND to unlock.
- **MK38.1** — SHA-256 cryptographic-dominance quorum fix.
- **MK39** — made the freeze *enforceable*: a mediator, a **mutagen-boundary monkey-patch gate** that hard-fails any unmediated tag write, and a **user-canonical source path** (filenames/folder names recognised as human intent without reopening the inference vector). Phase I/II/III containment.
- **MK39.1 L4** — simplicity + dedup-safety sub-sprints. Combined regression suite: **320/320 passing**.

This MK37.2-era wiring + the MK38.0 freeze + the MK39 gate stack is the foundation everything after it sits on. Nothing in Eras VIII–X touches the mediator, the gate, or the freeze.

## 6.9 Era VIII — Operational Hardening (MK11 / MK12, Tasks 1–29, 2026-07-12 → 2026-08-22)

A **Council of Three** (Architect / QA Lead / Ops Engineer) review followed by five weeks of live on-device iteration. Authoritative doc for Tasks 1–14: **`SDD_MK12.md`**.

| Task(s) | Date | Outcome |
|---|---|---|
| 1 | 07-12 | MTP deep-clean hang, genre contamination, folder splintering, planner crash — see §7. Root cause of the hang: Explorer/WPD COM-host poisoning, not the `.Items()` algorithm; `preflight.ensure_run_once()` was never called from the deep-clean path. `adb_delete.py` built. `purge-genre-cache` + `merge-splintered-folders` CLI modes. |
| 2 | 07-15 | full-sync ran `reorganize_device()` 3× per run (once per revolution) → run it once after all 3. `audit`'s 3× repetition kept (load-bearing for genre-tier quota economy). |
| 3 / 3b / 3c / 3d | 07-15 | genre graph `_build_graph()` was structurally inert (built inside Rev 1's `if cohort:` branch → empty Rev 1 skipped it every run). Fixed. MK38.0 stays frozen — added a read-only `preview-genre-consolidation` CLI instead of unlocking. `dry_run` wiring across `SpiralOrchestrator`/`LibraryAuditor`/`cli_runner`. |
| 4 / 4b | 07-16→17 | `wpd_transfer.py`'s WPD scan could hang indefinitely (a blocked COM call holds the GIL → an in-process watchdog can't fire) → subprocess isolation + a real OS kill + a `quiet_timeout_s` **and** `max_duration_s` dual guard (the second catches a live-lock the first is blind to). `preflight._cycle_wpd()` had always targeted `"WpdMtp"` — a service that doesn't exist; the real name is **`WPDBusEnum`**. The WPD reset had silently never worked, ever. |
| 5 | 07-17 | overnight full-device run resilience. `cli_runner.py` never called `preflight.ensure_run_once()` (the GUI path did) — fixed. Even after all fixes + a reboot + freeing internal storage, the **SD card itself is too full/slow to enumerate** — a real flash-pressure hardware ceiling, the standing blocker for overnight full-device runs. |
| 6 | 07-17 | `localsend_transfer.py` — WiFi/HTTP, internal storage only, send-then-`adb mv`. `LOCALSEND_ENABLED=False` until a live send+move confirmation. Live-confirmed end-to-end 2026-08-18; then broke again (mTLS, §7). |
| 7 | 07-18 | dry-run accuracy + content-sync correctness audit. |
| 8–14 | 07-18 | native hardware-aware integration: LRCLIB synced lyrics (8, live-confirmed); storage-aware FLAC/MP3 fallback with Liked/playlist override (9, live-confirmed); **direct ContentProvider write — investigated, confirmed dead** (10 — the provider is non-exported; `SecurityException`; `run-as` refused — a manifest property of a locked production build); AcoustID/MusicBrainz fingerprint fallback wiring (11); TuneMyMusic CSV fast-refresh (12); ListenBrainz discovery (13 — wired, user declined broad use); offline listening telemetry (14 — blocked by the same wall as Task 10). Implemented partly by a **concurrent second agent session**; every claim independently re-verified (the `feedback_fork_scope` lesson). |
| 15 | 07-19 | opt-in `COMTransport` + COM free-space fallback. First live test (07-20): two real bugs found and fixed. |
| 16 | 07-30 | ADB-over-WiFi (TCP/IP) — `192.168.68.63:5555`. Live-confirmed 2026-08-19; `ADB_WIFI_ENABLED=True` persisted. |
| 17 | 07-30 | ADB connection diagnostics: `get_device_state()` (real state, not a boolean), `diagnose_windows_driver()`, `reset_adb_pairing()` + 3 GUI buttons. |
| 18 | 07-30 | a real ADB fix found live — elevated `pnputil /remove-device` on the `ADB Interface` PnP node + replug (Device Manager's summary `Status: OK` hides the stale binding). **Later found NOT reliable** — worked once, didn't reproduce. Also fixed a real `SystemExit`-vs-`Exception` crash (a `SystemExit` from a child wasn't caught by a bare `except Exception`). |
| 19 | 07-30 | the SD-card "0 files" finding traced to a real silent-skip bug (a scan failure was being treated as "empty"). |
| 20 | 08-05→09 | a real `sync_state` bug in the isolated COM-copy worker (fixed, live-confirmed 08-18). Exhaustive ADB re-fight **not resolved**. **An active VPN (ProtonVPN `ProTUN`) silently breaks LocalSend LAN discovery** — check for it first, always. |
| 21 | 08-18 | closed Task 20's open items; `discover_all()` fix was already done; LocalSend inbox debris checked clean. |
| 22 | 08-19 | **ADB flakiness ROOT CAUSE**: a genuine USB bulk-transfer **I/O error at the driver boundary** (`transport_usb.cpp: … write terminated: Input/output error` on the 256-byte AUTH write), caught with `ADB_TRACE=all`. **Fixed by swapping the USB cable AND the port** — held stable 95 s+ vs dropping in ~5 s. Supersedes the "protocol layer, not physical" conclusion. |
| 23 | 08-19 | `push_file`/`file_exists` confirmed working; `rename_file_on_device` has a real reproduced hang. |
| 24 | 08-19→20 | Task 8 (lyrics) + Task 9 (storage fallback) live-confirmed; Task 13 skipped (user declined). |
| 25 | 08-20 | **MAJOR**: a systemic bug in `_adb_cmd`'s `sh -c` calling pattern silently broke device enumeration, exists-checks, and more, **across the whole project**. |
| 26 | 08-20 | **INCIDENT**: `audit --dry-run` made 103 real device writes — Task 25's ADB scan fix exposed that `dry_run` isn't respected at that depth. Confirmed scope (103 confirmed duplicate pairs, delete-of-original failed on a separate `.Items()`-on-a-string bug). **No cleanup executed — deliberately stopped for a careful session.** |
| 27 | 08-21 | fixed all three flagged bugs. **SECOND live incident during re-verification** — a different, previously-unknown write path (the "Backtrack Reorg" pass) fired 1,150 real moves before being caught. Comprehensive fix to every write call site in `audit.py`. NOT re-verified end-to-end. |
| 28 | 08-21 | fresh session: full end-to-end live re-verification — **clean**: 7.76 h, 26,514 files, **33,033 `[DRY-RUN]` log lines, zero real-write signatures**. Superseded Task 27's "NOT done" note. Also found the Task 3 genre-graph "never builds on empty Rev 1 cohort" issue; added the "Restart Windows Explorer" GUI button. |
| 29 | 08-22 | Task 15 final live confirmation: `push_file`/`rename`/`delete_file` all exercised on a healthy session; core safety proven; two narrower gaps scoped (not fixed — ADB is the real default). |

## 6.10 Era IX — Library Curation (MK13, Tasks 30–40, 2026-08-22 → 2026-09-09)

Authoritative doc for Tasks 30–35: **`SDD_MK13.md`** (its §10 feature-gap register is reproduced and extended in §9 of this document).

| Task(s) | Date | Outcome |
|---|---|---|
| 30 | 08-22 | first REAL (non-dry-run) full-library `audit` via the GUI. Canary passed, then Rev 2 crashed (`FileNotFoundError [WinError 3]` on a temp dir — `_audit_device_folder` shares one `tmp_root` per folder, but 7 early-exit branches `rmtree`'d it unconditionally → first file to hit one deleted it for the rest). **Also made 87 real duplicate pairs** (82 in MF DOOM) — the full-push branch computed "canonical move" by comparing FOLDER parts only, never the filename → a tag-only fix got a new canonically-named copy pushed alongside the old file, delete-of-original skipped. Both fixed. The 87 pairs left on-device deliberately. |
| 31 | 08-22 | tiered plan. **Tier 1.5**: GUI dry-run was structurally broken for ALL spiral runs — `_spiral_run()` never accepted/passed `dry_run`; the Reorganise checkbox was read only in an unreachable `SPIRAL_ENABLED=False` branch. Fixed. **Interrupt 2**: `LibraryAuditor._log()` stored `log_callback` as `self._cb` but never called it — every GUI audit run was log-silent (CLI runs redirect the root logger, so they never showed it). Fixed. The stats bar reading 0/0/0 for a whole run is *expected*, not a bug (§9 G7a). **Interrupt (providers)**: all Groq models + `gemini-2.0-flash` decommissioned; `groq/compound*` + `gemini-3.6-flash` are current; `.tidal_session.json` looked stale but silently refreshes. **Interrupt 3**: playlists + prioritized album-completeness are legacy-pipeline-only (see Task 33). |
| 33 | 08-23 | plan to port playlists + prioritized completeness into `SpiralOrchestrator` (Parts A/B/C). |
| 34 | 09-01→02 | device cleanup requested, then **BLOCKED by a concurrent rooting session**. A peer session ran `fastboot oem unlock` via `uuu.exe` **twice** — both failed client-side, bootloader stayed locked, **but userdata was wiped both times** (`oem_unlock_allowed` never persisted → the bootloader wipes as an unconditional anti-tamper step). Not a full factory reset — apps, WiFi, `/data/data` survived; only `/storage/emulated/0` media was formatted. **Genre corruption**: the 8 h audit rewrote 1,797 SD files — the starvation fallback assigned the library-dominant African genre where no strong signal existed (Adele "19" → 9× Afrobeats + 1 Amapiano + 1 Soul Blues; "Alice In Chains" → "Alte"). Scope confirmed **small and localised** (~dozens of files), not a library-wide re-audit. **Post-wipe recovery (SD-only)**: gate the starvation fallback (Phase A); port album-completeness a/b/c into the spiral, offline-capable (Phase B); port playlists as M3U8 into the spiral (Phase C). yt-dlp confirmed the working download source. Internal storage UNSAFE to repopulate until rooting is decided. |
| 35 | 09-02→04 | make the dedup scan complete on-device + emit a category summary (the per-file `stat` Pass 1 never finished — folded a bulk `ls -lR` scan into `walkman_dedup.build_plan`). Audit run #4 (15.4 h) finished; found + fixed a double-count bug; deep-clean executed; the genre graph rebuilt + visualised + wired to the GUI; playlist edges were totally dead → fixed. |
| — | 09-04→06 | **MK13 five bodies of work** (see below). UI-tap favourites automation succeeded once the device was unlocked. The audit incident (Task-30-class, but killed mid-`_consolidate_duplicate_folders`) → the four-site pin. 8 curation tools built. `curate` spiral mode + `🧹 CURATE LIBRARY` button. |
| 36 | 09-07 | `walkman_album_normalize.py` rebuilt — canonical-Deezer-anchored per-album dedup + renumber (the "51-track Late Registration" class). Option B: `--fix-tags` rewrites the `TRCK` tag (which the player actually orders by), HARD delete. |
| 37 | 09-08 | wire the full `curate` pipeline for GUI use + `duration_verify` as a stage. `adb_transfer.copy_file_to_device` **safe overwrite** (`.__ovwtmp` sidecar + verify + swap — a failed push never destroys the original). `walkman_storage_rebalance._sh` timeout-safe + resumable. |
| 38 | 09-08 | `walkman_album_normalize --exhaustive` — the "IGOR still out of order" gap: a folder with clean `01..12` filenames but scrambled `TRCK` tags was invisible to the filename pre-filter. `--exhaustive` probe-gates every folder. Standalone GUI buttons for the IGOR-class fix + duration sweep. |
| 39 | 09-09 | **this session's first task** — README + `SDD_MK13.md` feature-gap pass: `SDD_MK13.md` §10 (gap register G1–G7 + acceptance criteria); `README.md` Part XII + stale-warning callouts on §6/§7/§9; `docs/md_to_docx.py`; memory + `run.py` shebang fix. |
| 40 | 09-09 | **this document.** |

**MK13's five bodies of work** (2026-08-29 → 09-06):
1. **Playlists & Favourites without root** — §5.7. The `write_text_file_to_device` folder-vs-file bug; the star-is-a-toggle problem; the wrong-artist matcher bug; the tier-2 fuzzy re-star.
2. **The audit incident and the four-site pin** — a canonical-path consolidation pass moved ~900 favourited/playlisted files (orphaning their DB rows and every M3U8 referencing them) because only 1 of `audit.py`'s 4 move paths honoured the pin. `_consolidate_duplicate_folders` (groups folders by last-path-component only, no pin) then began collapsing the `Artist/Album/` structure and merging good folders into a pre-existing `Music/Music/` nested-bug tree (~1,668 folders); the ADB daemon died mid-run; killed after 51 merges — which were file *copies* not moves (the source-folder delete threw first, on `.Items()`-on-a-string), so **no data lost**. Fix: the pin at all 4 sites + a `Music/Music/` guard.
3. **8 standalone tools** — `walkman_desplinter` (2,616 split albums, filename-keyed), `walkman_deluxe_merge` (59 pairs + Deezer renumber), `walkman_fav_upgrade` (dupes inside favourited albums), `catalog_fill_scoped` (absent AND partial, fuzzy device re-check), `mislabel_redownload` (delete-then-refetch), `walkman_cover_fill` (Sony shows EMBEDDED art only — ~40–50 % had none), `walkman_year_backfill`, `walkman_storage_rebalance`, plus the read-only `walkman_incompleteness_scan` (5-axis: cover/tag sample, catalog gaps, playlist gaps, folder splinters, storage split).
4. **The completeness matcher** — routing through `DeviceLibrary._find_best_entry` **regressed** the numbers (it picks one folder; a split album has several — 19/19 read as 6/19). Shipped a flat `norm_album → {fuzzy_norm_title}` index unioning *every* folder mapping to an album name. `catalog_completeness.html`: 44 followed artists (30 deep), 455 studio albums — 80 complete / 180 partial / 195 absent, ~4,245 missing tracks — "broad but shallow".
5. **GUI integration** — the `curate` spiral mode; `covers` + `year_backfill` on every device-touching mode.

**Structural findings of the era** (the takeaways): (a) *state keyed to a file path needs the pin at EVERY move site* — the incident was a coverage bug, not a logic bug; (b) *favourites survive a full DB rebuild* (content/tag re-match), *playlists do not* (relative `.m3u8` paths break on any move); (c) *at library scale, exact-normalised title matching is wrong ~15–30 %, one-directionally* — it inflates "missing".

## 6.11 Era X — `src/` Reorganisation + Git (Part XI, 2026-09-08)

A 488-item flat directory (226 `.py` files — 120 live, 84 ad-hoc `test_*.py`, ~23 dead patches; 47 state JSONs; 39 snapshot zips (45 MB); ~120 MB Spotify exports + a decompiled HiRes player; 254 MB logs; no VCS) → a git repo with an `src/` layout. Two commits: a pre-reorg snapshot, then the reorg (234 files moved as renames — history preserved).

The one real risk was **path plumbing**: 120 modules used flat imports and `Path(__file__).parent / "x.json"` (which would now write to `src/`). Fixes: `config.py` gained the path anchors; **`BASE_DIR` redefined to `STATE_DIR`** (one line repointed all 38 `config.BASE_DIR / "*.json"` references); 14 tool scripts' `ROOT = Path(__file__).parent` → `<repo>/state`; 6 more `__file__.parent` state sites + 4 bare-relative sites → `<repo>/state`; subprocess launches → `cwd=config.SRC_DIR` + absolute script paths. Headless-verified (93 buttons == baseline; `_STAGE_MATRIX["curate"]` intact; delegators write to `state/` not `src/`; 1,341 tests collect). The live click-through was deferred (device disconnected).

## 6.12 Era XI — Launch fix + Feature-Gap reconciliation (Part XII, 2026-09-09)

- **`run.py` launch fix** — VS Code Code Runner honoured the new `#!/usr/bin/env python3` shebang → `/usr/bin/env python3` doesn't exist on Windows → exit 1. Shebang removed. Runtime interpreter confirmed = anaconda base (§3.2).
- **The feature-gap reconciliation** — this document's §9. The README's §6/§7/§9 describe pre-spiral behaviour; the reconciliation is now `SDD_MK13.md` §10 / README Part XII / §9 below.

---

# 7. Bug & incident register

Every documented defect, in the format: **symptom → root cause → fix → verification**. Ordered by severity class, then chronology. "P0" = data loss or its risk; "P1" = the run fails / produces wrong device state; "P2" = degraded / cosmetic / diagnostic-only.

## 7.1 P0 — data-loss incidents (all resolved, all verified)

| ID | Date | Symptom | Root cause | Fix | Verification |
|---|---|---|---|---|---|
| **INC-01 audit-dry-run-writes-1** | 2026-08-20 | `audit --dry-run` made **103 real device writes** (tag-write + canonical-move push; delete-of-original failed on a separate bug → 103 confirmed duplicate pairs) | Task 25's ADB-scan fix *exposed* that `LibraryAuditor`'s write paths (`_audit_one_device_file`, `_normalize_folder_names`, `_cleanup_all_mixed_folders`, `_cleanup_mp3_after_flac`, `_audit_device_folder`, `_consolidate_duplicate_folders`, the Backtrack Reorg pass) call `mtp.copy_file_to_device` / `delete_file_on_device` / `rename_file_on_device` / raw `InvokeVerb` with **zero check of `self.dry_run`** — honestly documented in a code comment, which did not stop it | every real-write call site gated behind `self.dry_run`, logging `[DRY-RUN] Would …` | Task 28 (fresh session): 7.76 h, 26,514 files, both the main batch loop **and** the Backtrack Reorg pass — **33,033 `[DRY-RUN]` lines, zero real-write signatures** |
| **INC-02 audit-dry-run-writes-2** | 2026-08-20 | during re-verification of INC-01's fix, a **second, previously-unknown write path** (the "Backtrack Reorg" post-batch pass) fired **1,150 real moves** before being caught and killed | the same class as INC-01 but a code path the first grep missed; this path's delete logic was correct so no duplication, but it was an unauthorised real write during a labelled dry-run | comprehensive fix to every write call site (Task 27); `.Items()`-on-a-string bug routed through the dispatcher's `delete_file_on_device()` | Task 28 (as above) |
| **INC-03 shared-tmp-rmtree** | 2026-08-22 | first REAL full-library audit crashed at Rev 2: `FileNotFoundError [WinError 3]` on a temp dir (`audit.py:3219`) | `_audit_device_folder` shares **one `tmp_root` per folder** (`cleanup_tmp=False`), but 7 early-exit branches in `_audit_one_device_file` did `shutil.rmtree(tmp_dir)` unconditionally → the first file to hit any of them deleted the shared dir out from under the rest | all 7 `rmtree` calls gated on `if cleanup_tmp:` | live re-run, per-folder progress visible, no crash through folder 1740+ |
| **INC-04 canonical-move-dup (MF DOOM)** | 2026-08-22 | the same real audit run made **87 duplicate pairs** on-device (82 in MF DOOM) | the full-push branch computed "canonical move" by comparing **FOLDER parts only, never the filename** → a track needing only a tag fix (already in the right folder) got its new canonically-named copy pushed alongside the old plain-named file, and delete-of-original was skipped because "the folder didn't change"; also mis-stamped audit state against the stale key | compare full old-vs-new device path (folder + filename), not folder alone | subsequent runs; the 87 pairs left on-device deliberately (fix-then-cleanup) |
| **INC-05 internal-storage wipe** | 2026-09-01/02 | the Walkman's internal `/storage/emulated/0` media was **factory-formatted** (twice). SD card intact. Apps / WiFi / `/data/data` survived | a **concurrent peer session** ran `fastboot oem unlock` via `uuu.exe` twice; both failed client-side and the bootloader stayed locked, **but the bootloader wipes userdata as an unconditional anti-tamper step** when `oem_unlock_allowed` was never persisted (`settings get global oem_unlock_allowed` → null) | not a code bug — a device-contention + rooting-attempt hazard. Mitigations: `internal_music_manifest.json` so the next run detects a wipe; `[[feedback_cross_session_device_contention]]` — coordinate before live device ops; rooting PAUSED, internal storage UNSAFE to repopulate until decided | recovery project ran SD-only; internal not repopulated |
| **INC-06 deep-clean permanent purge** | 2026-08-22 | 65 soft-deleted files under `Music/.deleted` on internal storage permanently gone (not recoverable) | a `.deleted` purge finalised the T31.3 MF DOOM cleanup — each file was a verified duplicate with its canonical twin confirmed present | low impact by design — nothing unique lost, only the undo window. Documented so future triage of MF DOOM counts knows why | `adb shell` confirmed `Music/.deleted` gone, `Music/MF DOOM` still 104 files (correct) |
| **INC-07 KLINK file lost** | 2026-09-07 | 1 file lost during the curate tail | a move/verify edge in an early `storage_rebalance` | recovered as MP3; `walkman_storage_rebalance._sh` made timeout-safe + per-file resilient + resumable; `adb_transfer` given safe-overwrite (`.__ovwtmp` sidecar) | subsequent cleanup passes; 1 file recovered |
| **INC-08 stat-quoting deep-clean exposure** | ongoing | unresolved whether past deep-clean deletions had false positives from a stat-quoting bug | `[[project_stat_quoting_bug_dataloss_exposure]]` — a quoting bug in an on-device `stat` call could have mis-identified files. Two independent transport stacks (WPD + WinUSB) were also hitting real I/O errors on the same cable/port at the time | **OPEN** — ask the user before assuming moot. The cable/port swap (INC-P1-13) removed the I/O-error contributor | partial — the physical-layer cause is fixed; the historical-deletion question is not closed |

## 7.2 P1 — run-fails / wrong-device-state (all resolved unless noted)

### 7.2.1 The Rev 14 "why isn't this visible" investigation (four hypotheses)

The symptom: newly-synced files showed blank metadata **only** in the Sony Music app — correct everywhere else (Android file browsers, third-party players, the ZX500 file-picker).

- **Hypothesis B (confirmed — the biggest fix ever shipped)**: `config.ID3_VERSION = 3` expressed intent, but `mutagen.save(v2_version=3)` **silently drops v2.4-only frames** (`TDRC`, `TIPL`, `TMCL`, `TSOP`, `TSOA`) unless `update_to_v23()` is called first. 22 ID3-save sites across 4 files; **zero called it**. Any input file that arrived as v2.4 (most modern taggers default to v2.4) silently lost its year, performer credits, and sort-names on every save — including the audit pass. **Present since Rev 8.** Fix: `id3_helpers.py` — `save_easy_mp3()` / `save_v23_id3()` / `write_zx500_tags()`, each calling `update_to_v23()` before save; all 22 sites routed through them; runtime call-order verification. **1,417 v2.4→v2.3 downgrades in a single real-device audit (LOG-9).**
- **Hypothesis A (confirmed)**: the Sony Music app does not query Android MediaStore — it has a private SQLite DB populated on its own scan cadence. The Rev 13 `MEDIA_SCANNER_SCAN_FILE` broadcasts did nothing for it. Fix: `walkman_app_refresh.py` — `ui_tap` (menu → Update database, preserves favourites/counts/EQ), `pm_clear` (opt-in, wipes them), `off`. Package auto-detected.
- **Hypothesis C (confirmed)**: ZX500 firmware decodes only baseline JPEG reliably; progressive JPEGs (streaming CDN default) and PNGs intermittently/mostly fail. Rev 13 embedded raw bytes verbatim. Fix: `cover_art.py` — normalise any input to baseline JPEG ≤ 500 px ≤ 90 KB; Pillow optional (passthrough + warning).
- **Hypothesis D (corrected)**: the fourth hypothesis from the source analysis was refuted by an audit of the actual code.

### 7.2.2 The rest — chronological

| ID | Rev/Task | Symptom | Root cause → fix | Verified |
|---|---|---|---|---|
| INC-P1-01 | Rev 2 | metadata blank on most tracks | ID3v2.4 silently ignored → `save(v2_version=3)` (superseded by Hyp B) | yes |
| INC-P1-02 | Rev 6 | 100 % "Folder not found" | `WALKMAN_STORAGE = "Memory Card"` — a string that never existed → default `"Internal shared storage"` + Detect button | yes |
| INC-P1-03 | Rev 3/6 | genre 403 on every request | Spotify `/v1/artists` needs extended access; Development Mode = 403 → `genre_client.py` waterfall | yes |
| INC-P1-04 | Rev 5 | corrupted/incomplete device files | `CopyHere()` async → poll loop 30 s; concurrent `CopyHere` crash MTP → serial queue | yes |
| INC-P1-05 | Rev 9 | tracks skipped that should copy ("Intro" everywhere) | flat title set false positives → structured `(artist, album) → {titles}` index | recovered dozens/sync |
| INC-P1-06 | Rev 14.1 | reorganise thread had no preflight / DB-refresh hooks | wiring gap → added the hooks | LOG-9 |
| INC-P1-07 | Rev 14.1 | `NameError: _ps_exe is not defined` (`wpd_transfer.py`) | function-local var + nested helper using `global` → moved both to module scope | LOG-9 |
| **INC-P1-08 dialog-watcher-never-started** | Rev 14.2 | a Win11 "Copy File" dialog sat unclicked for 30 min, blocking an overnight run — the exact thing the module was built to prevent | **`dialog_watcher.start()` was never called anywhere in the codebase since Rev 13** — callers only ever invoked `set_cancel_flag()`, which gave the impression the watcher was active. For three revisions every run needed manual dialog clicks | `dialog_watcher.start()` called unconditionally in `WalkmanSyncApp.__init__` | subsequent overnight runs |
| INC-P1-09 | Rev 14.2 | the Fluent "Copy File" dialog's only real `Button` is "Cancel"; Enter-key fallback would press it → silent transfer failure | Win11 Fluent renders actions as XAML hyperlinks → try `Hyperlink → Text → Button`; Cancel-safety denylist; Tab+Space nav; Enter-key fallback refuses Copy/Replace dialogs | LOG-driven |
| **INC-P1-10 windows-update-reboot** | Rev 14.3 | "the computer shut down mid-sync" three times | it didn't — `Get-WinEvent ID=41` showed no shutdown; three `TrustedInstaller` restarts in 6 min = Windows Update forced-install (the sync's CPU load masked the update download) | `session_guard.py` — advisory pending-restart warning + per-batch `wal_checkpoint(TRUNCATE)` (mid-run reboot now costs ≤ 1 batch) | forensics; `preflight_check.py` companion |
| INC-P1-11 | Rev 14.6 | 5 h 14 m → 83/2270 tracks, projected 118 h | six stacking pathologies (flat 180 s × 9 waterfall; streamrip hidden 3× multiplier; Gemini 429 storm no backoff; `UnicodeEncodeError` at import; ADB `_exists` False for every root; post-scan disconnect killed the run) → adaptive timeouts + circuit breakers + UTF-8 + robust `_exists` + 3× reconnect | MC 4.33× speedup, 90 cells |
| INC-P1-12 | Rev 14.8 | `adb push` targeting a directory, filename missing from the remote path | **ADB contract bug** — `adb_transfer` expected `dest_parts[-1]` = filename; `mtp_transfer_com` treated `dest_parts` = folder only → aligned both on folder-only + `src.name` | LOG-12 markers |
| **INC-P1-13 file-blocking-folder** | Rev 14.9 | 177/177 ADB transfers fail `adb: error: stat failed … Not a directory` | on the device, `<Album>` was sometimes a **FILE** — leftover from pre-14.8 runs where the broken contract pushed content to paths that became files → `device_scrub.scrub_device` removes blockers; `_attempt_push_with_recovery` walks ancestors, removes the blocking file, retries once | LOG-13 → Rev 14.9.2 confirmed |
| INC-P1-14 | Rev 14.9 | `adb push` exit 1 while `N file pushed` in the same stderr (with `No space left`) → treated as failure → COM fallback couldn't create the folder (file already there) | `_parse_adb_push_output` — `N≥1` = success regardless of exit code; log the stderr warning prominently | LOG-13 |
| **INC-P1-15 instrumentation-lying** | Rev 14.9.1 | the correct `CRITICAL [FreeSpace] INSUFFICIENT SPACE` fired, and the sync wrote to the full volume anyway for 1 h 45 m | three bugs in the volume-choosing code — F1 GUI clobber of `config.WRITE_STORAGE`; F2 router returning primary on `-1`; the `None.strip()` crash killing the whole index (one missing `or ""`) | Detect made advisory; router prefers measured-healthy fallback; `(result.stdout or "")` | LOG-14 |
| INC-P1-16 | Rev 14.9.1 | tidaldl capped at 69 % success, `tidaldl_url` 0/15 | stale TIDAL session token — worth **40×** any code change in the MC → `CRITICAL [TIDAL/auth]` startup check (`session.check_login()`, ~500 ms) | MC; startup line |
| INC-P1-17 | Rev 14.9.2 | 34 playlists arrived at Stage 4 with 0 tracks; `[M3U8] No tracks for '<name>'` spam | `spotify_client.fetch_and_build` got `[]` per playlist (no 403, silent); the local-export rescue checked `if pl_name in api_playlist_names` (**key presence**, not content) → skip when `track_map.get(pl_name)` is **truthy** instead | test + `[SpotifyLocal] Refilled N playlists` counter |
| **INC-P1-18 African-Giant-splintering** | Rev 14.9.2 | Burna Boy *African Giant* on the device: 3 tracks "Afrobeats", the rest untagged/mislabelled; 19 tracks → 19 genres | **the pipeline had no notion of "album" as a consolidation unit** — `genre_client` returns per-track data against a waterfall; a Gemini 429 mid-tracklist makes it worse but is not the root cause → `_consolidate_album_genres` at end of Stage 2 (modal specific genre per `(album_artist, album)`); MetaKey invalidation so the audit re-tags device files | `test_consolidation.py`; later refined in Rev 14.9.5 (over-correction) |
| INC-P1-19 | Rev 14.9.2 | `WinError 2` — file not found — pushing a downloaded+converted track | `_tag_file` converts raw AAC → sibling `.mp3`, `unlink()`s the `.m4a`, but **returned `None`** → callers pushed the original `.m4a` path → `_tag_file` returns `Path` from every branch; both call sites capture it | ≥ 5 tracks recovered per LOG-14 |
| INC-P1-20 | Rev 14.9.2 | `Device files to audit: 0` on a populated device → Stage 8 a no-op | `_enumerate_device` → `mtp.scan_device_audio` routed through the ADB layer that had already misbehaved; one scan failure killed the whole audit → retry + `reset_storage_cache` + CRITICAL on a silent zero | LOG-14 patch 7 |
| INC-P1-21 | Rev 14.9.3 | every track on many albums numbered "01" → visual splintering | `spotify_local_data.py:360` hardcoded `"track_number": "1"` in the empty-playlist fallback | LOG-15 |
| INC-P1-22 | Rev 14.9.5 | Rev 14.9.2's consolidation forced a 7-track Hip-Hop album to an outlier "Cloud Rap" | `_BROAD_GENRES` excluded Hip-Hop/R&B/Pop/Rock/Indie → over-specificity → narrowed to `{"", "unknown", "world", "world music", "various"}` + a two-tier (album → artist modal) consolidation | 132 tests |
| INC-P1-23 | Rev 14.9.6 | `adb shell find` output crashed the run (`UnicodeDecodeError 'charmap' 0x8d`) → index disabled for whole runs → 614 slow `_exists` probes | Python's platform-default cp1252 decoder on Windows → `encoding="utf-8", errors="replace"` at 5 subprocess sites | `test_rev1496` incl. a cp1252-would-have-crashed sanity check |
| INC-P1-24 | Rev 14.9.6 | Gemini breaker trips ~90 s into Phase 1.5+2 → every subsequent genre fallback returns `{}`; Groq connected and idle | `_claude_genre_fallback` went straight to Gemini, bypassing the `ai_helper.call_ai` Groq waterfall → rewritten as Gemini-direct then Groq-via-`call_ai` | MC: recovers ~544 tracks/run |
| **INC-P1-25 defender-lock-mislabel** | Rev 14.9.7 | **600 `[Errno 13] Permission denied` + 71 `WinError 32` tag-write failures over 13 h (~13 % of transfers)** — the root cause of "incorrectly labeled" tracks reported across many runs | yt-dlp/tiddl finish writing the temp file; mutagen opens it within ms; Windows Defender has it briefly locked (clears in 100–300 ms). Pre-fix the failure was hard → file transferred with whatever tags it had | catch `PermissionError`/`OSError` separately, retry 50/200/800 ms; MK17 P1 adds a copy-to-owned-temp-then-atomic-replace third tier | MC: 600 → ~90 mislabeled/run |
| INC-P1-26 | Rev 14.9.7 | `audit` fired `GET api.spotify.com/v1/me/tracks` 12.8 h into an `OFFLINE_MODE` run → `403` | Rev 14.9.5's offline wiring missed `audit._fetch_liked_track_ids` (its own `sp.current_user_saved_tracks` call) → route through `spotify_local_data.get_liked_uris()` when offline | `test_rev1497` |
| INC-P1-27 | Rev 14.9.7 | 5 ADB pushes fail on truncated long-paren filenames (MAX_PATH) | `_safe(name, 60)` cut a closing paren off → after truncation, if `(`/`[`/`{` counts exceed closers, strip from the orphan opener + trailing connectors; `Run the World (Girls)` preserved | 10 paren cases + idempotency |
| INC-P1-28 | Task 1 | MTP deep-clean hang (device 98.6 % full, couldn't delete) | **not** the `.Items()` enumeration algorithm — the shared `explorer.exe` COM host accumulates stale MTP sessions across killed PowerShell processes; `preflight.py` had the fix (`_close_walkman_explorer_windows`, `_cycle_wpd`) but **it was never called from the deep-clean path** | `preflight.ensure_run_once()` wired in; auto Explorer/WPD recovery on `hung_gi == -1`; `adb_delete.py` fallback; all deletes routed through `mk37_wiring.idempotent_destructive_op` | code-review + dry-run replay (device fixed-install) |
| **INC-P1-29 WPD scan indefinite hang** | Task 4 | `wpd_transfer.py`'s WPD scan could hang forever; an in-process thread watchdog never fired | a blocked COM call holds the GIL → the watchdog thread can't run → subprocess isolation + a real OS-level kill; then a **second gap** found live — a *live-lock* (fast-returning calls, zero progress) that a quiet-timeout watchdog is structurally blind to → an independent wall-clock `max_duration_s` cap | both guards live-confirmed working together |
| **INC-P1-30 WPDBusEnum** | Task 4b | `preflight._cycle_wpd()` had **always** targeted service `"WpdMtp"` — which does not exist. The WPD reset had silently never worked, ever, until 2026-07-17 | wrong service name → **`WPDBusEnum`** | fixed; still, the SD card itself remained too full/slow to enumerate — a real hardware ceiling |
| INC-P1-31 | Task 18 | a real `SystemExit` crash — a child raised `SystemExit`, not caught by `except Exception` | `SystemExit` inherits `BaseException`, not `Exception` → catch it explicitly where a clean shutdown is wanted | Task 18 retry |
| INC-P1-32 | Task 19 | SD card "0 files" | a scan failure was being treated as "empty" (silent skip) → distinguish failure from empty | code trace |
| INC-P1-33 | Task 20 | LocalSend LAN discovery returns 0 peers despite the device being reachable | **an active VPN (ProtonVPN `ProTUN` tunnel) silently blocks LAN reachability** even when the Windows routing table looks fine → check for an "Up" VPN adapter FIRST; disconnect | reproduced twice, fixed twice |
| **INC-P1-34 adb_cmd sh -c** | Task 25 | device enumeration, exists-checks, and more silently broken **across the whole project** | `_adb_cmd`'s `sh -c` calling pattern quoted the inner command wrong → the device ran the wrong thing / nothing | fixed the calling pattern | Task 26+ (which then exposed INC-01) |
| INC-P1-35 | Task 23 | `rename_file_on_device` has a real, reproduced hang | a COM rename path that doesn't return under some device states | **scoped, not fixed** — ADB is the production default; low priority (Task 29) |
| INC-P1-36 | Task 30/MK13 | `write_text_file_to_device` created a **directory** `<playlist>.m3u8/` with a random tempfile inside — since ≈2026-04-30 | a contract mismatch with `copy_file_to_device` ("`dest_parts` is a folder; filename from `src.name`") → write to a proper local temp file named `filename`, then `copy_file_to_device` | all ~33 playlists import with exact track-count match |
| **INC-P1-37 MK13 audit incident** | 2026-09-05/06 | a canonical-path consolidation pass moved ~900 favourited/playlisted files, orphaning their `is_favorites` rows and every M3U8 referencing them; `_consolidate_duplicate_folders` then began collapsing `Artist/Album/` into a pre-existing `Music/Music/` nested tree; ADB daemon died; killed after 51 merges | **the favourites pin was at only 1 of `audit.py`'s 4 folder-move sites** (a coverage bug); `_consolidate_duplicate_folders` groups folders by last-path-component only and had no pin. The 51 merges were file *copies* not moves (the source-delete threw first) → **no data lost** | the pin at all 4 sites + a `Music/Music/` guard; recovery recipe (rebuild plan → rewrite M3U8 → rescan → re-star deleted-file favourites); favourites 2,007/2,270, playlists 2,850/3,214 restored |
| INC-P1-38 | Task 34 | genre corruption — 1,797 SD files rewritten by an 8 h audit; Adele "19" → 9× Afrobeats | the genre graph is `off` every run (100 % of cache = `source="phase1"`) → the starvation fallback assigns the library-dominant African genre where no strong signal exists | Phase A: gate the starvation fallback so it can't assign a genre with no confident same-artist/same-album evidence. Scope confirmed small (~dozens of files), not a library-wide re-audit | 40-artist stratified sample: 0 clearly wrong; only Adele + a stray "Alte" on 2 rock artists |
| INC-P1-39 | Task 35 | the per-file `stat` Pass 1 of the dedup scan never finished on-device | one `adb shell stat` per file across ~8 k files over a ~1.2 MB/s link | folded a bulk `ls -lR` scan into `walkman_dedup.build_plan` (`[[task35_fast_dedup_scan]]`) — scan-duplicates went from a multi-minute hang to ~45 s |
| INC-P1-40 | Task 36/38 | *Late Registration* showed 51 tracks; *IGOR* played out of order despite clean filenames | (a) per-album duplicate accumulation from different download providers' numbering conventions; (b) a folder with clean `01..12` filenames but **scrambled `TRCK` tags** — the player orders by `TRCK`, and `album_normalize`'s filename pre-filter never looked | `walkman_album_normalize.py` rebuilt (canonical-Deezer-anchored, `--fix-tags` rewrites `TRCK`, `--exhaustive` drops the filename pre-filter and probe-gates every folder) | dry-run verified on *Late Registration* (clean 21-track result); the `--exhaustive` run itself is §9 G6 (pending) |

## 7.3 P2 — degraded / cosmetic / diagnostic (representative)

| ID | Rev/Task | Item | Resolution |
|---|---|---|---|
| INC-P2-01 | Rev 14.5 | `WinError 1450` misread as "out of disk" | it's GDI-handle exhaustion → `resource_monitor.py` (warn/throttle/abort); can't reclaim leaked handles (restart Windows) |
| INC-P2-02 | Rev 14.5 / stale-title | GUI window title stuck at "(Rev 12)" for six revisions | bumped; still drifts ("Rev 14.9.11" now) — §1.3 |
| INC-P2-03 | Rev 14.7 | reorganize dry-run reported `Moved: 6162, Errors: 0` — both lies | "Moved" counted planner queue items; "Errors: 0" hid a consumer abort. `dialog_watcher` false-attribution (shared cancel flag) → dedicated `_dw_abort_flag`; summary says "Queued (dry-run): N" |
| INC-P2-04 | Rev 14.9.6 | 186 of 611 Google genre scrapes were duplicate artists ("LO-FI BEATS" ×22) | session artist-genre cache (A1) — ~15.5 min/run saved |
| INC-P2-05 | Task 2 | `walkman_reorganize.py` logs "Parallel pull: 4 workers" — false | `ThreadPoolExecutor` imported, never instantiated; one producer + one consumer thread only. Cosmetic; not "fixed" (adding real device-I/O concurrency is the MTP-corruption risk class) |
| INC-P2-06 | Task 31 | GUI audit runs completely log-silent past `[Spiral/Rev2] Audit/tag` | `LibraryAuditor._log()` stored `log_callback` as `self._cb` but never called it; CLI runs redirect the root logger so they never showed it → `_log()` now calls `self._cb(msg)` |
| INC-P2-07 | Task 31 | stats bar reads 0/0/0 for the whole spiral run | *expected* — `_spiral_run` calls `orch.run()` as one blocking call, one refresh at the end. Not fixed (needs a progress-callback thread) — §9 G7a |
| INC-P2-08 | Task 31 | Groq models + `gemini-2.0-flash` decommissioned by the providers | `_GROQ_MODELS` → `groq/compound` + `groq/compound-mini`; Gemini → `gemini-3.6-flash` with a `maxOutputTokens` floor of 256 (the new model "thinks" and eats small budgets). **Second time a provider decommissioned models out from under the project** |
| INC-P2-09 | Task 22 (post-fix) | `ADB_LIBUSB=1` can't start the daemon on this platform-tools build (34.0.5) | dead end — don't suggest it without checking for an updated platform-tools |
| INC-P2-10 | ongoing | `.venv_spotiflac` on the Bash tool's PATH lacks `spotipy` → `python run.py` from Bash fails | run with the full anaconda-base path — `[[project_runtime_interpreter]]` |
| INC-P2-11 | Rev 14.9.7 | 58 `[ResourceMonitor] Resource pressure climbing` warnings over an hour (handles 8013→8416), no crash | below the 12000 throttle threshold; leak rate small enough that a 13 h run never approaches abort. Watch, don't fix |
| INC-P2-12 | Rev 14.9.1 | `_find_ffmpeg()` can silently fail even with ffmpeg on PATH (exotic `PATHEXT`, UNC paths, trailing whitespace) | extended search: `which("ffmpeg")` → `which("ffmpeg.exe")` → `config.FFMPEG_EXE` → conda/pip-adjacent → Choco/Scoop/winget/Program Files → `%BASE_DIR%/tools/ffmpeg/bin/`; "not found" escalated to CRITICAL |

## 7.4 Standing patterns (the meta-findings)

1. **"Recovery code exists but isn't wired into the failing path."** INC-P1-08 (dialog watcher never started), INC-P1-28 (preflight never called from deep-clean), INC-P1-30 (WPD reset targeting a non-existent service since forever), Task 5 (`cli_runner` never called preflight), INC-P1-37 (the pin at 1 of 4 sites). The MK33 CTO named it; it recurred at least five more times. **New destructive/recovery code must enumerate every path that reaches it.**
2. **"Dry-run being clean does not guarantee the real-write path is bug-free."** INC-03/04 only manifested when device state and tag-diff logic interacted in a way a dry-run's "would push" log line doesn't exercise.
3. **The device's own instrumentation and command results lie.** `CopyHere` success on size 0; `adb push` exit 1 on success; scan returns 0 on a USB burp; `Device Manager: Status OK` hiding a stale driver binding. Verify everything.
4. **External dependencies change underneath the project.** Genre 403 (Spotify access expired), Groq + Gemini model decommissions (×2), LocalSend mTLS (device app update), streamrip's deezloader path removed, all Groq models retired. **Check provider model names / deprecations before assuming a code bug.**
5. **Physical layer first.** The ADB flakiness chased for months across keys/hub/screen-lock/`pnputil` was a real USB I/O error fixed by a cable+port swap. `ADB_TRACE=all` gives a packet-level answer in a minute.

---

# 8. Task ledger

The `task_plan.md` record. Tasks 1–14 are detailed in `SDD_MK12.md` and §6.9; Tasks 30–40 in `SDD_MK13.md` and §6.10. This is the index.

| # | Title | Era | Status |
|---|---|---|---|
| 1 | MTP deep-clean hang / genre contamination / folder splintering / planner crash (Council of Three) | MK11 | Done — INC-P1-28, §7 Issues 1–4 |
| 2 | Pipeline efficiency pass (reorganize 3×→1×) | MK11 | Done |
| 3 / 3b / 3c / 3d | Genre-graph accuracy; MK38.0 unlock investigation; consolidation preview; dry_run wiring | MK11 | Done — graph-wiring fixed; freeze kept; `preview-genre-consolidation` CLI |
| 4 / 4b | WPD scan subprocess isolation + dual guard; live-device retries; WPDBusEnum | MK11 | Done — INC-P1-29/30 |
| 5 | Overnight full-device run resilience | MK11 | Done — but the SD flash-pressure ceiling remains the standing blocker |
| 6 | LocalSend as default transport | MK11 | Built; live-confirmed 08-18; **broke again (mTLS) — §9 G4** |
| 7 | Dry-run accuracy + content-sync correctness audit | MK11 | Done |
| 8 | Synced lyrics via LRCLIB | MK12 | Done, live-confirmed |
| 9 | Storage-aware FLAC/MP3 fallback + Liked/playlist override | MK12 | Done, live-confirmed |
| 10 | Direct ContentProvider write | MK12 | **Confirmed dead** — non-exported provider, `SecurityException` |
| 11 | Wire up AcoustID/MusicBrainz fingerprint fallback | MK12 | Wired; needs a valid API key |
| 12 | TuneMyMusic CSV fast-refresh | MK12 | Done (lower priority) |
| 13 | Self-hosted discovery via Explo + ListenBrainz | MK12 | Wired; user declined broad use |
| 14 | Offline listening telemetry | MK12 | Blocked by the same wall as Task 10 |
| 15 | Opt-in COMTransport + COM free-space fallback | MK12 | Done; 2 bugs found + fixed on first live test |
| 16 | ADB over WiFi (TCP/IP) | MK12 | Done, live-confirmed; `ADB_WIFI_ENABLED=True` |
| 17 | ADB connection diagnostics | MK12 | Done — 3 GUI buttons |
| 18 | pnputil ADB fix + SystemExit crash | MK12 | Crash fixed; the pnputil fix **is not reliable** (INC-P1-13 in memory) |
| 19 | Explorer restart + SD 0-files silent-skip | MK12 | Done |
| 20 | sync_state bug in isolated COM worker; ADB re-fight; VPN/LocalSend | MK12 | sync_state fixed + confirmed; ADB not resolved here (Task 22 did it); VPN worked around |
| 21 | Close out Task 20's open items | MK12 | Done |
| 22 | ADB flakiness root cause (USB I/O error) + cable/port swap | MK12 | **Done — the real fix** |
| 23 | Task 15 live confirmation; `rename_file_on_device` hang | MK12 | push/exists confirmed; rename hang scoped, not fixed |
| 24 | Tasks 8/9 live-confirmed; Task 13 skipped | MK12 | Done |
| 25 | `_adb_cmd` `sh -c` systemic bug | MK12 | **Done — INC-P1-34** |
| 26 | INCIDENT: audit --dry-run real writes; scope assembled; no cleanup | MK12 | Investigated; stopped deliberately — INC-01 |
| 27 | Fix the 3 bugs; 2nd live incident (Backtrack Reorg); comprehensive fix | MK12 | Fixed; not re-verified here |
| 28 | Full end-to-end live re-verification | MK12 | **Done — clean, 33,033 dry-run lines, 0 writes** |
| 29 | Task 15 final live confirmation | MK12 | Done; 2 narrow gaps scoped |
| 30 | Real-run crash + canonical-move dup bug | MK13 | **Done — INC-03/04** |
| 31 | Tiered plan; dry-run structural fix; log-silent audit fix | MK13 | Done — INC-P2-06/07, Tier 1.5 |
| 33 | Port playlists + prioritized completeness into SpiralOrchestrator | MK13 | **Wired 2026-09-02** — remaining gap is the manual load step + un-ported smart playlists (§9 G3) |
| 34 | Device cleanup → BLOCKED by rooting; internal wipe; genre corruption; post-wipe recovery | MK13 | Recovery done (SD-only) — INC-05, INC-P1-38 |
| 35 | Make dedup scan complete on-device + category summary | MK13 | **Done — INC-P1-39** (device-test was pending; folded into the engine) |
| 36 | `walkman_album_normalize` per-album dedup + canonical renumber | MK13 | Done; `--fix-tags` added |
| 37 | Wire the full curate pipeline for GUI + duration-verify | MK13 | Code done + compile-clean; **not run E2E — §9 G6** |
| 38 | `album_normalize --exhaustive` (IGOR class) | MK13 | Code done; **not run — §9 G6** |
| 39 | README + SDD_MK13 feature-gap pass | Part XII | **Done (this session)** — §9 |
| 40 | This comprehensive master SDD | Part XII | **This document** |

**Cross-cutting open items** (from the planning files, not tied to one task): the rooting decision (internal storage repopulation blocked); the SD flash-pressure enumeration ceiling; the genre-cache `source="phase1"` fix (Task 33 Part C, deferred); a user DB rescan + re-star of `restar_merged.json` (~260) + spot-check; INC-08 (historical deep-clean false-positive question).

---

# 9. Current state & feature-gap register

**This section is authoritative where `README.md` and this document disagree; the README is then the defect.** It is (1) a contract of record — what the wired system does *now*, with anchors — and (2) a remediation spec with acceptance criteria. Reproduced and kept in sync with `SDD_MK13.md` §10 and `README.md` Part XII. Verified against the live tree 2026-09-09 (device reconnected: `NW-ZX500Series` on ADB).

## 9.1 Which button reaches which engine

| Button (`main.py`) | Thread | What actually runs |
|---|---|---|
| `▶ START SYNC` | `_sync_thread` | `SPIRAL_ENABLED` defaults **True** → `_spiral_run("full")` → `SpiralOrchestrator`. The legacy `WalkmanSyncAgent.run_sync()` in the same method is **unreachable** unless `SPIRAL_ENABLED=False`. |
| `⬇ DOWNLOAD ONLY` / `🔍 AUDIT ONLY` / `🔀 REORGANISE` | resp. threads | `_spiral_run("download" / "audit" / "reorganize")` |
| `🧹 CURATE LIBRARY` | `_curate_thread` | `_spiral_run("curate", dry_run=<Reorg-screen checkbox>)` |
| `⚡ FULL PIPELINE` | `_full_pipeline_thread` | the **only** path still calling `WalkmanSyncAgent.run_sync()` — the Stage 0–8 waterfall `README.md` §7 documents |

## 9.2 Gap register

| # | README says | Reality (wired, with anchor) | Status / class |
|---|---|---|---|
| **G1** | §6: 5 buttons | `main.py` builds ~93: the 6 core buttons + `⚡ FULL PIPELINE` + `🧹 CURATE LIBRARY` + ~80 `_tool_btn` entries. §88 / Part XII §95 are the current lists. | Doc lag |
| **G2** | §7: "All 9 Stages" (Stage 0 → Stage 8) | that is the **legacy `WalkmanSyncAgent` waterfall**. `▶ START SYNC` runs `SpiralOrchestrator "full"` (`_STAGE_MATRIX`, 19 stages, 3 revolutions). 9 stages describe `⚡ FULL PIPELINE` + the `SPIRAL_ENABLED=False` fallback only. `run_sync()` calls in `_audit_thread`/`_reorganize_thread`/`_sync_thread` are dead code by default. | Doc lag / drift |
| **G3** | §7 Stage 7: "the tool writes `.m3u8` … The Walkman's music player reads these" — reads as automatic + complete | **(a) Fixed 2026-09-02:** playlist + prioritized completeness (once legacy-only) wired into the spiral — `completeness` stage (Rev 1, `run_completeness_pass()`, `rank_followed_artists()` ranks by liked engagement) + `favsync` stage. **(b) Open:** `favsync` *writes* the M3U8s but cannot *load* them — it logs a WARNING to manually trigger the device "Update database" rescan and re-star deleted favourites (`walkman_favplaylist_apply.py favorites`). Smart / streaming-history playlists (`smart_playlists()`) **never ported**. `MEMORY.md`'s "NOT fixed" line is now stale. | Partial — prioritization closed; automatic load + smart playlists not |
| **G4** | §9 "Method 0: LocalSend … working optional transport" | **Broken.** The Walkman's LocalSend app now requires **mutual TLS**; `http://<ip>:53317/api/localsend/v2/info` returns raw TLS-Alert bytes, HTTPS → `TLSV13_ALERT_CERTIFICATE_REQUIRED`. `localsend_transfer.py` speaks plain HTTP only → every attempt fails → ADB/COM fallback. `LOCALSEND_ENABLED=False`. Root-caused 2026-08-22 (`task_plan.md:3021`). | Root-caused, not fixed |
| **G5** | §6 implies `🔀 REORGANISE` is a safe "clean up folders" button | `reorganize` mode runs `walkman_reorganize.reorganize_device()`, which has **no favourited/playlisted pin** (the pin lives in `audit.py`). `curate` deliberately avoids the `reorganize` stage (uses `desplinter` + `deluxe_merge`); `reorganize` mode does not. M3U8 lines break until the run's own `favsync`; a *deleted* favourited file loses its star (a *moved* one is content-rematched and survives). | Known residual |
| **G6** | §86 / §88 / Part XI §93 present `curate` + per-stage buttons as ready | wired + compile-clean, but the full `curate` chain and `walkman_album_normalize --exhaustive` (the "IGOR out of order" fix) have **never been run end-to-end from the GUI** — the device was asleep/ADB-down at every session close through 2026-09-08. The 3 cleanup passes that did run used `--fix-tags`, not `--exhaustive`. **Unblocked 2026-09-09** — device reconnected. | Unverified, not broken |
| **G7a** | §6 "Stats Bar … shows live counts" | reads **0/0/0 the whole run** on spiral modes (`_spiral_run` calls `orch.run()` as one blocking call; `_update_audit_stats()` fires once at the end). | Known UX gap (`task_plan.md:3065`) |
| **G7b** | §8 / §24: the genre graph as an active inference source | 100 % of `.genre_cache.json` rows carry `source="phase1"`, which `_build_graph()` doesn't trust → `graph=off` every revolution → the starvation fallback (the genre-bleed mechanism). Task 33 Part C (thread real provider identity) deferred. | Partially mitigated; root fix outstanding |
| **G7c** | — | `audit.py._consolidate_duplicate_folders` groups folders by **last path component only** → merges distinct same-titled albums by different artists (§6.10 body 2). Why `curate` uses `walkman_desplinter` instead of a full `audit`. | Known residual |
| **G7d** | prior findings: `adb_transfer.pick_storage_balanced()` "built but never wired" | still never called — but functionally **superseded** by `walkman_storage_rebalance.py` + the `storage_rebalance` stage. | Cosmetic dead code — no longer a feature gap |

## 9.3 The shape of it

Every gap is one of three: **doc lag** (G1, G2, part of G3 — the README's §1–§14 predate `SpiralOrchestrator`); **"built but not loaded / not on the failing path"** (G3 load step, G5, G7a — §7.4 pattern 1); **root-caused and scoped but not yet done** (G4 mTLS, G6 exhaustive run, G7b genre-source).

## 9.4 Remediation specs — acceptance criteria

Each is a checkable end state. "Verified" = ran against a connected `NW-ZX500Series`, not just headless. An agent picking up a gap implements against this list.

**G1** — [ ] §6 stops presenting a complete-looking list (callout added — sufficient), OR §6's table is regenerated from `main.py`; [ ] §88 (or an appendix) carries a generated `button → thread → stage/tool` table covering every `_btn`/`_tool_btn`.
**G2** — [x] a §7 lead callout tells the reader `▶ START SYNC` runs the spiral; [ ] a section documents `_STAGE_MATRIX` verbatim so §7 can stay legacy-only.
**G3** — target: after a `full`/`curate` run with a connected device, playlists load and favourites are correct with **≤ 1 explicit GUI prompt**, never a silent log WARNING as the only signal. [ ] `favsync` triggers the device rescan itself (automation exists in `walkman_app_refresh`); [ ] `favsync` auto-runs the deleted-favourite re-star queue when non-empty; [ ] decision recorded: port `smart_playlists()` or declare it dropped; [ ] verified: one playlist + track count match in-app, zero manual taps beyond the one prompt.
**G4** — target: LocalSend works over mTLS **or** is removed from the dispatcher and the docs. [ ] `localsend_transfer.py` does client-cert + pairing, OR `LOCALSEND_ENABLED` + the dispatcher branch are deleted and README §9 Method 0 becomes a historical note; [ ] `transport_selftest.py` LocalSend step passes a real send+move, OR is removed; [ ] no path silently attempts LocalSend and swallows a TLS error as "unreachable".
**G5** — target: no GUI-reachable stage moves/deletes a favourited/playlisted file without honouring `walkman_dedup._load_favplaylist_protected_paths()`. [ ] `walkman_reorganize.reorganize_device()` loads the set and (a) never deletes a protected file, (b) forces a protected file's destination to its current path; [ ] test: a protected file in a reorg plan is left in place; [ ] verified: a dry-run `reorganize` reports 0 protected-file moves.
**G6** — [ ] `🧹 CURATE LIBRARY` Dry-run ON completes E2E, exit 0, canary passes, no unhandled exception; [ ] one real dry-run `album_normalize --exhaustive` shows a sane plan; [ ] a real `--exhaustive` run; then IGOR / Late Registration / NOIR verified in-app to play in order after a rescan; [ ] `progress.md` records the outcome.
**G7a** — [ ] a progress callback updates the bar mid-run, OR §6 is corrected (callout covers the doc side).
**G7b** — [ ] `genre_client` writes a real provider name into `.genre_cache.json` `source`; [ ] a fresh run logs `graph=on` in Rev 2/3.
**G7c** — [ ] folder-key becomes `(norm_artist, norm_album)` from tags, not last-path-component; [ ] two same-titled albums by different artists are not merged in a dry-run.
**G7d** — [ ] `pick_storage_balanced` deleted, OR a one-line comment points to `walkman_storage_rebalance.py`.

---

# 10. Conclusion

## 10.1 Architectural assessment

The system began as a 500-line CSV tag writer and is now a ~120-module curation platform whose design is entirely reactive — every structural decision is traceable to a specific failure (§6, §7). The parts that are healthy:

- **The transport dispatcher** (`mtp_transfer.py`) — the one layer that never drifted from its stated intent. It absorbed a COM→ADB primary swap, an ADB-over-WiFi lifecycle, workload-aware routing, and a (failed) LocalSend backend as isolated changes.
- **The semantic-integrity stack** (MK37–39) — the mediator + mutagen-boundary gate + MK38.0 freeze. After the "everything became Afrobeats" incident this is genuinely defense-in-depth: an unmediated tag write raises, and inference writes to semantic fields fail closed.
- **The reconciliation posture** (MK34+) — the system verifies device state rather than trusting its own commands. This is the correct response to a transport layer that lies (§7.4 pattern 3).
- **Resilience** — per-batch checkpointing, resumable tools, GDI-handle throttling, Windows-Update detection, dialog auto-dismiss. A 15–20 h `curate` run survives a mid-run reboot at a cost of one batch.

The parts that are not:

- **`config.py` sprawl** — ~1,540 lines, one flat namespace, ~23 `*_ENABLED` flags, no grouping. Every task adds one or two. Named as debt 2026-07-30, unaddressed.
- **The genre graph is effectively off** (§9 G7b) — the `_source` field never propagated through the Phase-1/1.5/2 waterfall, so the graph builder trusts no cache entry, so the starvation fallback (the bleed mechanism) dominates.
- **Two orchestrators** — the spiral is the default; the legacy pipeline is 90 %-dead code that still owns the streaming-history smart playlists (§9 G3). This is drift the docs have not caught up with.
- **The stats bar** never updates mid-run (§9 G7a).
- **`walkman_reorganize.py` lacks the favourites pin** (§9 G5) — the same coverage-bug class as §7.4 pattern 1, un-fixed.

## 10.2 Hard limitations (not solvable in code)

| Limitation | Consequence |
|---|---|
| ZX500 firmware ignores ID3v2.4 | every write must be v2.3 with `update_to_v23()` first |
| `media.db` is behind a non-exported provider; no root; locked bootloader | favourites and playlists can only be applied via UI automation / `.m3u8` files; play counts / EQ presets are untouchable from a PC |
| Sony reads **embedded** cover art only (no `folder.jpg`) | art must be embedded in every file |
| the player orders albums by the `TRCK` **tag**, not the filename | a clean-looking folder can still play out of order |
| Android 9 toybox has no `unzip` | no album-ZIP transfer optimisation |
| the SD card is under flash pressure — too full/slow to fully enumerate | overnight full-device runs are constrained; this is the standing blocker |
| free streaming sources only (user constraint); ~612 tracks have no rights in this account's region | the ~1,659-tracks-per-6h ceiling is catalog coverage, not efficiency — unmovable without a paid provider (declined) |
| the device firmware's LocalSend now requires mutual TLS | LocalSend is non-functional until client-cert + pairing is built, or it is removed |
| MTP/COM is single-threaded and the shared `explorer.exe` COM host poisons after ~3–4 scans | no device-I/O concurrency; periodic Explorer restarts |

## 10.3 Roadmap / deferred work

1. **Run the `curate` pipeline end-to-end** (§9 G6) — now unblocked. This is the immediate next step.
2. **Close G3** — wire the device rescan + re-star into `favsync`; decide on smart playlists.
3. **The rooting decision** — until made, internal storage cannot be repopulated. If abandoned, remove the internal-storage code paths.
4. **G7b** — Task 33 Part C: thread real provider identity through the genre waterfall so the graph builds.
5. **G4** — decide: build LocalSend mTLS, or delete it.
6. **G5** — the reorganize pin.
7. **`config.py`** — group the flags (a nested config object or per-feature files).
8. **Retire the legacy pipeline** — once the spiral has smart playlists, delete `WalkmanSyncAgent.run_sync()` and the `SPIRAL_ENABLED=False` branch.
9. **Documentation** — regenerate README §6 from `main.py`; document `_STAGE_MATRIX` in a stable place.

## 10.4 Risks & mitigations

| Risk | Mitigation |
|---|---|
| a destructive tool has a move/delete path that doesn't honour the pin (§7.4 pattern 1) | every destructive tool loads `_load_favplaylist_protected_paths()`; new code review checks *every* path that reaches a delete/move; INC-P1-37 is the cautionary tale |
| a dry-run that is clean but the real path is buggy (§7.4 pattern 2) | live re-verification with a broad real-write log monitor (Task 28 pattern); the 87-MF-DOOM-dupes incident happened *after* a clean dry-run |
| cross-session device contention (the user runs concurrent agent sessions) | `[[feedback_cross_session_device_contention]]` — coordinate before any live ADB/device op; INC-05 (the internal wipe) was a peer session |
| an external provider changes underneath the project (§7.4 pattern 4) | check model names / API deprecations before assuming a code bug; `groq/compound*` + `gemini-3.6-flash` are the current AI models |
| a mid-run Windows Update reboot | `session_guard` per-batch checkpoint; advisory pending-restart warning; all long tools resumable |
| investigation-only agent forks may still write code | `[[feedback_fork_scope]]` — always verify a fork's output independently |
| ADB link instability | cable/port swap is the real fix (INC-P1-13); `ADB_TRACE=all` diagnoses in a minute; ADB-over-WiFi is a wired fallback |

## 10.5 Success metrics (from the era logs)

| Metric | Value | Source |
|---|---|---|
| Rev 14 Hypothesis B fix | 1,417 v2.4→v2.3 downgrades in one real audit | LOG-9 |
| Rev 14.6 download-scheduling speedup | 4.33× mean across 90 MC cells | `_mc_sim.py` |
| Rev 14.6 `tiddl` circuit breaker | ~17 h of dead time saved on a 4 k-track run | MC |
| Rev 14.9.1 finding | refreshing the TIDAL token = 40× any code change | MC |
| Rev 14.9.6 | ~544 tracks/run recover a genre (Groq fallback); ~15.5 min/run saved (artist cache); MC 9 → 714 | LOG_16 |
| Rev 14.9.7 P1 | mislabel rate ~13 % → ~2 % | LOG_16_1 MC |
| Task 28 dry-run verification | 33,033 `[DRY-RUN]` lines, 0 real writes, 7.76 h, 26,514 files | live |
| MK39.1 L4 regression suite | 320/320 passing | — |
| Rev 14.x cumulative test suite | 188 across 7 suites (Rev 14.9.7); +MK8 51; +MK13 65 | — |
| curation post-fills (last full pass) | favourites 2,007/2,270; playlists 2,850/3,214; ~980 duplicates removed; 814 files consolidated; 59 deluxe pairs merged; ~5,900 renumbers; 813 gap-fill tracks; storage internal 1 % → 69 % | `progress.md` cont.50 |
| download ceiling | ~1,659 tracks / 6 h session (catalog-coverage limited) | MC |

---

# Appendix A — companion documents & SDD lineage

| Doc | Location | Era | Role after this SDD |
|---|---|---|---|
| `SDD_SpotifyTunerMK4_Rev14.docx` | `docs/sdd_history/` | MK3–MK4 | historical; §6.2 |
| `walkman_sdd_rev6_complete … rev12` | `docs/sdd_history/` | Rev 5–12 | historical; §6.2 |
| `walkman_sdd_MK6.0 … MK6.9`, `MK8` | `docs/sdd_history/` | MK6/MK8 | historical; §6.3, §7 (MK8 patch notes) |
| `walkman_sdd_MK15, MK16, MK18–MK22` | `docs/sdd_history/` | MK26–MK36 (renumbered) | the full CTO archive (reviews, KANBAN, MC tables) — §6.4–§6.7 |
| `SDD_MK37_MK37_1_MK37_2.md` | `docs/` | MK37–MK39.1 | **still authoritative for the mediator/gate/freeze internals** — §3.5, §6.8 |
| `SDD_MK12.md` | `docs/` | MK11/MK12, Tasks 1–14 | still the detail source for Tasks 8–14 — §6.9 |
| `SDD_MK13.md` | `docs/` | MK13, Tasks 30–35 | still the detail source; its §10 == this doc's §9 (kept in sync) — §6.10 |
| `README.md` | root | all | the human quick-start; Part XII == this doc's §9 |
| `task_plan.md` / `progress.md` / `findings.md` | root | live | authoritative for "right now"; this SDD for the settled design |
| `spotifytuner_graph.json` | `state/` | MK36 | the codebase architecture graph |
| `CLAUDE.md` | root | all | the agent execution profile + the authoritative `src/` layout statement |

# Appendix B — log markers & diagnostic signatures

| Marker / signature | Meaning |
|---|---|
| `[DRY-RUN] Would …` | a gated real-write call that was skipped — expect thousands in a clean dry-run |
| `POST_TRANSFER_HASH_MISMATCH` / `_verify_remote_size` failure | MTP/COM returned success on a partial write; the executor falls back to `adb push` + re-verify |
| `CRITICAL [FreeSpace] INSUFFICIENT SPACE` | the write volume is (near) full — trust it (§7 INC-P1-15 was the code ignoring it, now fixed) |
| `CRITICAL [TIDAL/auth] Session token … REJECTED` | re-authenticate before Stage 0 (`python -m tidal_dl`) |
| `graph=off` in a revolution config line | the genre graph didn't build — §9 G7b (currently every run) |
| `[Gemini/CircuitBreaker] Disabling Gemini for this session` | ~90 s in; the Groq fallback should take over (Rev 14.9.6) |
| `[DialogWatcher] ERROR LOOP DETECTED` / `_dw_abort_flag` | a persistent error dialog tripped the abort (real — vs a plain user/sync cancel, Rev 14.7) |
| `INTERNAL_REDIRECT_ACTIVE` | dedup saw internal storage used as SD fallback |
| `DEVICE_INVENTORY_IS_LIVE=False` | the ADB inventory query failed 3× — proceeding fail-open |
| `SKIPPED — semantic write freeze active` | the MK38.0 freeze blocked an inference-sourced genre write (correct) |
| `nav_failed` (deep-clean) | PowerShell navigation to the device is failing — degraded MTP session; reset (Explorer restart / replug) |
| `[Router] … → SD card (… free)` | Rev 14.4 per-file storage-routing decision |
| `Backtrack: N OK, M failed, 0 reorganised into canonical path` | the audit Backtrack Reorg pass result (INC-02's path) |
| `ATTENTION REQUIRED` (end of Stage 0) | MK17 P5 run verdict — tag-write or COM-verify failures, or unknown-free routing fired |
| exit `code=0` from `cli_runner` | the pipeline completed; does **not** mean the device state is correct (LOG-15 lesson) |

# Appendix C — the `state/` directory (2026-09-09)

All gitignored. `config.BASE_DIR / "<name>"` resolves here.

```
album_normalize_tagfix_state.json     resumable TRCK-rewrite progress
artist_completeness_report.json       per-followed-artist album audit (raw)
burnaboy_expected_discography.json    a scoped per-artist discography snapshot
catalog_partial_albums.json           albums present-but-incomplete
catalog_status_compact.json / .filtered.json   the actionable completeness lists
completeness_report.json              album-completeness output
corrupt_redownload.json               files flagged corrupt, to refetch
cover_fill_state.json                 resumable cover-embed progress + art-present record
deferred_transfers.jsonl              >100 MB files for manual transfer
duration_verify_report.json / _categorized.json / _state.json   the duration cross-check
fav_upgrade_restar.json               stars to re-apply after fav_upgrade deletes
favorites_playlists_plan.json         THE plan — every Liked/playlist track → current path (also the pin source)
favplaylist_apply_state.json / .upgrade.json   resumable UI-tap favourites progress
genre_graph.json                      the persisted artist-to-artist genre graph
genre_overrides.json                  hard genre overrides (bypass the waterfall)
internal_music_manifest.json          lets the next run detect an internal-storage wipe
MANIFEST.json / mk37_2_architecture.json / mk35_default_policy.json   MK-era manifests + policy doc
manual_mislabel_findings.json         hand-curated wrong-content list
mislabel_delete_list.json / _redownload_pending.json / mislabel_restar.json   the mislabel-fix pipeline
reorg_rollback.json                   walkman_reorganize / promote rollback journal
restar_combined.json / _merged.json / _nomatch.json   consolidated favourite re-star queues
spotifytuner_graph.json               the codebase architecture graph (MK36)
streaming_scores.json                 streaming-history priority scores
walkman_audit_report.json             per-file audit outcome
walkman_snapshot.json                 full device inventory
walkman_tag_snapshot.json             per-file tag dump (offline analysis / dedup / completeness)
year_backfill_state.json              resumable year-tag progress
```
Not shown (created on demand): `sync_state.db`, `.deep_clean_progress.json`, `.dedup_log.json`, `.dedup_plan.json`, `.genre_cache.json`, `.spotify_metadata_cache.json`, `.tidal_session.json`, `.tidal_album_cache.json`, `.mk34_audit.jsonl`, `.walkman_device_lib_cache.json` (in `%TEMP%`), per-tool lock files.

---

*End of `SDD_SpotifyTuner_Complete.md` v1.0. Rebuild the `.docx` with `python docs/md_to_docx.py docs/SDD_SpotifyTuner_Complete.md` (anaconda base interpreter). Keep §9 in sync with `SDD_MK13.md` §10 and `README.md` Part XII.*
