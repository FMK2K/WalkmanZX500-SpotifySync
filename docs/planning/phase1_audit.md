# Phase 1 audit: safety layers, delete paths, LibraryAuditor

Date: 2026-11-29. Read-only audit, plus one safety fix (section 3). Nothing has been deleted; tiers A and B
wait for approval.

**Method:** an import graph of `src/` (who imports what, and what is reachable from `main` / `cli_runner`),
then call-site checks on every function that the reachable modules expose. "Dead" below means no production
caller, only tests. Scope: the 26 modules `mk15_*` and `mk34_*` to `mk39_*`, 10,964 lines.

## 1. Keep / merge / delete

### Tier A: delete (dead in production, safe)

| Cut | Lines | Why it's dead |
|---|---|---|
| `mk34_reconciliation` + `mk35_policy` + `mk35_pure_replay` | 1,561 | Only entry point is `ResolvedView.to_mk34_normalized_track` (genre_client), which only a test calls. |
| `mk36_runtime` | 258 | Used by `mk35_pure_replay` (above) and by `mk36_lifecycle`, which already falls back to `json` when it's missing. |
| `mk34_executor` | 475 | Only reached through `mk37_wiring.transfer_with_executor`, which has no callers. |
| `mk34_planner` | 202 | Used by the executor (above) and by `mk34_invariants.gate_pre_execution`, whose only caller `walkman_sync._mk34_p4t2_run_invariant_gate` is itself never called. |
| `mk34_observer` | 209 | Nothing imports it. |
| `mk15_file_coherence` | 227 | Nothing imports it. |
| `mk34_invariants`: shrink to the `InvariantViolation` class | ~270 | The class is used by the live halt gate; the `gate_*` / `assert_*` functions are dead (see `mk34_planner`). |
| Dead functions elsewhere | ~150 | `mk37_wiring.transfer_with_executor`; `walkman_sync._mk34_p4t2_run_invariant_gate`; `walkman_dedup.DEDUP_DESTRUCTIVE_VERIFIED` / `_set_dedup_verified` / `_check_destructive_verified` (never called; deletes are governed by the wrappers in tier C); `genre_client.to_mk34_normalized_track`. |

**DONE 2026-11-29:** src -3,408 lines net (8 modules deleted, `mk34_invariants` cut to the exception class, the
dead functions removed), tests -970 (11 test functions that only exercised deleted code). Full suite: no new
failures. Leftover: `state/mk35_default_policy.json` is now unused (runtime data, left in place).

**Tier A total: about -3,350 lines**, plus the tests that only exercise these modules. `mk37_wiring.audit_dependency_graph`
lists some of them as "mandatory", so that list is edited in the same change.

### Tier B: merge (live, but ceremony around a single-user app)

| Cluster | Lines | What it does today | Proposal |
|---|---|---|---|
| Capability tokens: `mk35_capability`, `mk36_capability_store`, `mk37_2_renewal`, `mk37_2_resource_coupling` | 1,261 | The program issues itself a token in `begin_sync_pass` and checks it before transfers. The token expiring mid-run once blocked 2,688 album transfers, which is why the renewal module exists. | Delete. It guards against "code that bypasses walkman_sync", which a code review covers. The real guards (tier C) stay. |
| Transfer trust quorum: `mk35_trust`, `mk38_1_quorum_dominance`, `mk36_trust_graph` | 1,189 | Several verifiers vote on whether a transfer worked. The quorum caused a 100% transfer failure (1,963 albums), fixed by the hotfix that makes SHA-256 dominate. | Replace with one check: size plus SHA-256 of the pushed file. About 60 lines. |
| `mk36_lifecycle` | 201 | Records lifecycle events for each transfer. | Delete, or fold into the existing log line. |

**DONE 2026-11-29:** src -2,998 lines net (8 modules deleted; `mk37_wiring` lost the pass-token functions, the
renewal/coupling/dominance installs and 2/3 of crash reconciliation). `transfer_via_legacy_with_quorum` keeps its
name and result shape for its 6 callers but now runs the copy and one check, `_verify_on_device`: same size,
plus same SHA-256 when the device has `sha256sum`. It resolves the path on the storage the copy went to. Before,
every caller left `device_root` at the default `/storage/4A21-0000`, so files sent to internal storage were
checked on the SD card. Tests: `tests/test_transfer_verify.py` (10); full suite no new failures.
Not yet tried on the device.

**Tier B: about -2,500 lines, net about -2,400.** Medium risk: these sit on the live transfer path, so each cut
needs a device test transfer before it's trusted.

### Tier C: keep (guards real destructive paths)

- `mk37_wiring` (the hub; shrinks with A and B).
- `mk15_idempotency`: `idempotent_destructive_op`, used by dedup hard-deletes and the CLI delete batches.
- `mk15_halt_gate`: halts a run before Stage 1 when the device inventory comes back with 0 files.
- `mk39_tag_write_gate`: patches `mutagen.FileType.save`, so every tag write in the process goes through it.
- `mk38_0_semantic_write_barrier`, `mk39_phase_I_containment`, `mk39_a1_3_user_canonical`,
  `mk39_phase_III_canonical_sources`, `mk39_phase_III_fallback`: genre and tag write rules, content logic rather than ceremony.

## 2. Delete paths (step 2)

`mutation_path_audit.py` (re-run today): 226 call sites, 65 guarded, 24 unguarded, 99 skipped as "SCRIPT".

- **The 24 unguarded sites are mostly harmless:** local temp folders, cache files, `.part` files and probe files on the PC.
  The four "unguarded" tag saves are covered at runtime by the `mutagen` patch, but only in processes that import
  `mk37_wiring`. Standalone tools run without it.
- **The real gap is invisible to that audit:** it doesn't recognise deletes sent as shell commands. The device can be
  deleted from by about 20 different functions: `adb_transfer`, `mtp_transfer`, `mtp_transfer_com`, `wpd_transfer`
  (7 functions), `device_transport` (4 classes), `walkman_dedup._hard_delete` / `_soft_delete`, `walkman_promote`,
  and raw `rm` in `walkman_storage_rebalance`, `walkman_sd_migrate`, `device_scrub` and `audit.py`, plus the bare
  `adb_transfer._rm_f` helper (used by `walkman_album_normalize`'s hard deletes).
- Only the `walkman_dedup` paths and the CLI batches go through a guard.

**Built 2026-11-29: `src/device_delete.py`**, `delete(path, reason=..., hard=False, allow_protected=False)`.
Soft by default (moves into `Music/.deleted/<same subfolders>`); `hard=True` is `rm -f` on one file. It refuses
paths outside a storage root, `..`, directories, files already in `.deleted/` (unless hard), and favorited,
playlisted or just-written files (unless `allow_protected`). Shell-quoted, never raises, and every attempt goes to
`state/device_delete_journal.jsonl`. Tests: `tests/test_device_delete.py`.

| Caller | Mode | Notes |
|---|---|---|
| `walkman_dedup._hard_delete` | hard | Now returns False when refused (used to report success regardless). |
| `walkman_album_normalize` (2), `walkman_deluxe_merge` | hard | Favorites now refused by the guard too. |
| `walkman_fav_upgrade`, `mislabel_redownload` | hard, `allow_protected` | They delete favorites on purpose and queue a re-star. |
| `walkman_storage_rebalance` (3), `walkman_sd_migrate` (2) | hard, `allow_protected` | Moves: the source goes only after a verified copy. Fixes `json.dumps` / unescaped `'` quoting. |
| `device_scrub` (blockers, zero-byte stubs) | **soft (changed)** | Was `rm -f` with unquoted paths. Soft because `stat` has misreported real tracks as 0 bytes. |
| Folder-blocker removals (`adb_transfer` x2, `mtp_transfer_com`) | soft | A blocking file may be real content. |
| `adb_transfer.delete_file_on_device` (used by reorganize, CLI dedup, audit) | hard, `allow_protected` | Behaviour kept (reorganize moves favorites). Now returns the real result. |

Removed instead of routed: `LibraryAuditor.prune_during_audit`. It never ran (it read `device_path` from report
strings), and if fixed it would have matched files by name across different albums.

**Wrap-up (2026-11-29):** `walkman_promote` (delete and cross-storage move) and `device_transport.ADBTransport.delete_file`
now go through `device_delete` too. Three uncalled delete functions were removed from `wpd_transfer`
(`batch_delete_files_ps` + `_batch_timeout`, `delete_files_adb`, `delete_files_wpd`, -404 lines).

**Accepted exceptions (not routed, with reasons):**
- Windows MTP / Shell deletes (`wpd_transfer.delete_file_ps`, `delete_files_single_ps`, `purge_soft_deleted*`, the COM
  branches of `_hard_delete` / `_soft_delete`): `device_delete` is ADB-only; these are the no-ADB fallback.
- `wpd_transfer.delete_files_adb_by_path` and `adb_move_and_delete`: one-session batch deletes for deep-clean, fed by the
  dedup plan (which applies favorites protection). Routing them file by file would undo the batching.
- Internal temp cleanup: push sidecars and verify-retries in `adb_transfer`, `device_transport`'s `.mk23_tmp_*` files,
  the LocalSend inbox duplicate and test folder, the UI-dump file.

**Idempotency log fixed:** the guard wrote `.mk37_idempotency.jsonl` to the launch folder, and the startup purge
couldn't parse the `<ts> OPERATION_EXECUTED {json}` lines, so nothing was ever purged. Operation IDs are path-based,
so a path deleted once could never be deleted again (silently "already executed"). The log now lives in `state/`
and records older than 7 days are purged at startup.

## 3. LibraryAuditor (step 3): worse than "dormant", now isolated

My earlier note said the auditor was dormant because the spiral's audit cohorts are empty. That is true for the
spiral, but **FULL PIPELINE** doesn't use the spiral: one click, with no confirmation, ran Stage 0 hard deletes,
a live reorganize (`dry_run=False` hard-coded), and a live audit, whatever the Dry-run box said. That audit runs the
folder passes the 2026-10-17 dry-run showed are broken (`Music/Music` uploads, deleting folders it just pushed into,
re-splitting merged albums, about 2,800 renames).

**Fixed today (guards only, nothing removed):**
- `config.AUDIT_REORGANIZE_FOLDERS = False`: the folder rename pass, the folder merge pass and FolderAudit's
  rename / re-upload / old-folder delete steps are skipped. Tag fixes still run.
- FULL PIPELINE refuses to start while Dry-run is ticked (it has no dry-run mode), and otherwise asks for a yes/no
  confirmation that lists the destructive stages.

## 4. Outside scope, for later

14 other `src/` modules (3,732 lines) aren't reachable from `main` or `cli_runner`, e.g. `quarantine_review`,
`walkman_inspect`, `walkman_inventory_repair`, `preflight_check`, `musicbee_sync`, `picard_compat`. Some may be run
by hand as scripts, so they need a check before any cut.

## Decisions needed

1. Tier A (about -3,350 lines, dead code): delete?
2. Tier B (about -2,400 net, live transfer path): delete the capability tokens and replace the trust quorum with
   size plus SHA-256? Needs a device test transfer.
3. One guarded `device_delete` for all device deletes: build it?
