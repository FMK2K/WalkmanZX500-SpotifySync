# Walkman Sync: How It Works and Why

### A guided design document for developers new to the project

**Version:** 2026-11-29 (after the "Better Than Both" plan, Phases 0 to 6).
**Replaces for day-to-day use:** nothing. `docs/SDD_SpotifyTuner_Complete.md` is still the full history and
incident register. This document is the one to read first.

---

## Preface: how to read this

This guide assumes you can read Python and know what a USB cable is. It does not assume you know anything
about Sony Walkmans, Android, audio formats or this codebase.

Each chapter follows the same pattern:

1. **The idea in one paragraph**: what the part does, in plain words.
2. **Why it exists**: usually a real failure that made it necessary.
3. **How it works, step by step**, with the actual code.
4. **A worked example** using real numbers from this library.
5. **Exercises**: small things to try. They are the fastest way to make the ideas stick.

Conventions:

- `code_font` is a file, function or command. Paths are relative to the repo root.
- **Example** boxes use real data from the owner's library (11,701 tracks, November 2026).
- **Remark** paragraphs are side notes: pitfalls, history, or "why not the obvious way".
- "The device" always means the Sony Walkman NW-ZX507. "The PC" means the Windows machine running this app.

---

## Contents

- Part I. The problem
  - 1 What this system is for
  - 2 The device and its quirks
- Part II. The architecture
  - 3 The map of the code
  - 4 Talking to the device
  - 5 The pipelines
- Part III. Safety
  - 6 Why the safety rules exist
  - 7 The guarded paths
- Part IV. Knowing the library
  - 8 Reading audio quality without copying files
  - 9 The desktop app
- Part V. Hands-on editing
  - 10 Editing tags safely
  - 11 Playlists and favorites
- Part VI. The device skin
  - 12 The Walkman Skin app
- Part VII. Working on the project
  - 13 Testing
  - 14 How to extend the system
  - 15 Decisions and their reasons
  - 16 Known limits and open items
- Appendix A. Glossary
- Appendix B. Answers to selected exercises

---

# Part I. The problem

## 1 What this system is for

### 1.1 The idea

The owner keeps their music in Spotify but listens on a Sony Walkman, a dedicated high-quality music player
that runs Android. This app keeps the Walkman's library in step with Spotify, and keeps it *tidy*:

1. Find the songs, albums and playlists in Spotify that are not on the Walkman yet.
2. Download them from free sources, preferring lossless FLAC.
3. Tag every file correctly (title, artist, album, genre, year, cover), in the exact formats the Walkman's
   player understands.
4. Copy them to the Walkman and check that each copy arrived intact.
5. Rebuild playlists and favorites on the device.
6. Curate: merge albums split across folders, remove true duplicates, fill missing covers and years, fix
   track order.
7. Since November 2026: let a person *browse* the library, see its real audio quality, edit tags by hand,
   edit playlists, and see a custom "cassette" now-playing screen on the Walkman.

### 1.2 The constraints

These have never changed, and every design decision bends around them:

| Constraint | What it means in practice |
|---|---|
| **Free sources only** | No paid streaming accounts. This is why "true" hi-res downloads are parked (chapter 15). |
| **FLAC preferred** | Lossless where a free source has it; MP3/AAC otherwise. |
| **Unattended** | Long runs happen overnight. Nothing may wait for a click. |
| **Never silently lose a file** | Every delete is guarded; every copy is verified. This is the most important rule. |

### 1.3 A mental model: three copies of the truth

```
   INTENT                      PC                           DEVICE
 ┌──────────┐   download   ┌──────────────┐   copy+verify  ┌──────────────────┐
 │ Spotify  │ ───────────▶ │ local files, │ ─────────────▶ │ Walkman storage  │
 │ likes,   │              │ caches,      │                │ + Sony player's  │
 │ albums,  │              │ state/ (DB,  │ ◀───────────── │ private database │
 │ playlists│              │ snapshots)   │   scan / read  │                  │
 └──────────┘              └──────────────┘                └──────────────────┘
```

Almost every bug in this project's history came from these three copies disagreeing. A file the PC thinks is
on the device isn't. A tag the PC wrote didn't show. A folder the PC moved lost its favorite star. When you
read a piece of code, ask: *which copy is this trusting, and what checks that it's right?*

### Exercises

1.1. Open `state/walkman_snapshot.json`. Which of the three copies is it? How old is it, and what refreshes it?

1.2. Name one thing that only the device knows and the PC can never read directly. (Hint: section 2.2.)

---

## 2 The device and its quirks

### 2.1 The idea

The Walkman is an Android 9 device with two storages and a Sony music player app. The player has strict and
mostly undocumented rules about files. Most of the "strange" code in this project exists to satisfy those rules.

### 2.2 Facts you need

| Fact | Consequence for the code |
|---|---|
| Two storages: **internal** at `/storage/emulated/0`, **SD card** at `/storage/<id>` (here `4A21-0000`). Music lives under `Music/` on each. | Every path must say which storage it is on. A check against the wrong one is a silent bug (chapter 7.3 tells the story). |
| The Sony player reads tags **itself** into its own private database. It ignores Android's media index (MediaStore) for display. | The PC can read MediaStore over ADB, but that's only an approximation of what the player shows. |
| **MP3 tags must be ID3 version 2.3.** Version 2.4 fields show up blank, with no error. | Every MP3 save uses `save(v2_version=3)`. |
| **Cover art must be a baseline JPEG, at most 500 px.** PNG and progressive JPEG are rejected or render badly. | All covers go through `cover_art.normalize_bytes`. |
| The player shows **embedded** cover art only. `folder.jpg` is ignored. | Covers are written into each file. |
| **Favorites and playlists live in the player's private database**, which can't be written without root. | Playlists: write `.m3u8` files the player imports on rescan. Favorites: tap the star by UI automation. |
| A favorite is tied to the exact file. **Delete the file and the star is gone**; a moved file keeps it after a rescan. | Destructive tools must never delete a favorited file by accident (chapter 7.4). |
| The player's media session (what other apps see) reports **playback position 0, always**. | The skin app keeps its own clock (chapter 12). |
| The device is **PIN-locked**. | Anything that needs the screen (the skin, the player's "Update database") is done by the owner, never automated past the lock. |

### Exercises

2.1. Why would a file with perfect ID3 v2.4 tags show a blank title on the Walkman, while the same file looks fine in
Windows Explorer?

2.2. A tool "moves" a favorited song by copying it to a new folder and deleting the original. What happens to the
star? What would have been safer?

---

# Part II. The architecture

## 3 The map of the code

### 3.1 The idea

One Python desktop app (`run.py` → `src/main.py`) plus about 120 flat modules in `src/`. Heavy device work runs
in subprocesses. All runtime data lives in `state/`, which git ignores.

```
run.py                 puts src/ on sys.path, starts the GUI
src/                   ~120 modules, imported flat: `import config`, `import adb_transfer as adb`
tests/                 pytest; conftest.py puts src/ on the path
state/                 runtime data (gitignored): snapshots, caches, sync_state DB, journals, thumbs/
docs/                  design docs (this one included), planning docs in docs/planning/
android/walkman_skin/  the on-device cassette app (Java, built without Gradle)
task_plan.md, progress.md, findings.md   the planning-with-files working notes
```

**Remark.** `src/` is *not* a package. Write `import config`, never `from src import config`. New code that writes
files must use `config.STATE_DIR` (or `config.REPORTS_DIR`), never `Path(__file__).parent`. That exact mistake
kept the tag scanner broken for two months (chapter 8.6).

### 3.2 The layers

| Layer | Main modules | Job |
|---|---|---|
| GUI | `main.py`, `library_index.py`, `tag_edit.py`, `plan_edit.py` | Pages, buttons, dialogs; read-only library views |
| Orchestration | `spiral_orchestrator.py`, `walkman_sync.py` (legacy), `cli_runner.py` | Decide which stages run, in which order; run tools as subprocesses |
| Intent | `spotify_client.py`, `spotify_local_data.py` | What the owner wants on the device |
| Download | `downloader.py`, `format_target.py` | Free-source waterfall, format choice |
| Metadata | `genre_client.py`, `genre_graph.py`, `cover_art.py`, `id3_helpers.py`, `lyrics_fetch.py` | Tags, covers, lyrics |
| Device model | `device_library.py`, `device_inventory.py`, `walkman_tree_gen.py`, `walkman_tag_scan.py`, `sync_state.py` | What is on the device, and its quality |
| Transport | `mtp_transfer.py` (router), `adb_transfer.py`, `mtp_transfer_com.py`, `wpd_transfer.py` | Move bytes to and from the device |
| Safety | `device_delete.py`, `mk37_wiring.py`, `mk15_idempotency.py`, `mk15_halt_gate.py`, `mk39_tag_write_gate.py` | Guard every delete, copy and tag write |
| Curation tools | `walkman_dedup.py`, `audit.py`, `walkman_desplinter.py`, `walkman_cover_fill.py`, ... | Library-shaping tools, dry-run by default |
| Config and state | `config.py`, `state/` | Flags and runtime data |

### 3.3 Running it

- GUI: `python run.py`, with the **anaconda base** interpreter (`C:\Users\FeisalK\anaconda3\python.exe`). Other
  Python environments on the machine lack `spotipy` or `pytest`.
- One tool: `python src/cli_runner.py run-tool <script.py> [flags]`. Only scripts in `_RUN_TOOL_OK` (in
  `cli_runner.py`) are allowed; add yours there.
- Tests: `python -m pytest tests/<file>.py` (see chapter 13 for why you run files one at a time).

### Exercises

3.1. Find where `config.BASE_DIR` is defined. Why does `config.BASE_DIR / "x.json"` end up in `state/`?

3.2. Open `cli_runner.py` and find `_RUN_TOOL_OK`. What happens if the GUI asks to run a script that isn't in it?

---

## 4 Talking to the device

### 4.1 The idea

The PC talks to the Walkman in two ways:

- **ADB** (Android Debug Bridge): a command-line tool that runs shell commands on the device and copies files.
  Fast and scriptable. This is the primary path.
- **MTP** (Media Transfer Protocol), through Windows' own COM interfaces: what Explorer uses. Slow, and it reports
  success on failures. Kept only as a fallback.

`mtp_transfer.copy_file_to_device(...)` is the router: callers ask for a copy and don't know which path ran.

### 4.2 How ADB calls are made

Everything goes through `adb_transfer._adb_cmd(args, timeout=..., check=...)`. A shell command is one string run
by the device's shell, so **every path must be quoted**:

```python
import adb_transfer as adb
path = "/storage/4A21-0000/Music/Father/Let's Kick His Ass!/01.flac"
adb._adb_cmd(["shell", f"stat -c %s {adb._shell_quote(path)}"])
```

`_shell_quote` wraps the path in single quotes and escapes any `'` inside it.

**Example (a real bug).** Three tools built commands like `f"rm -f '{path}'"`. For the album *Let's Kick His Ass!*
the apostrophe closed the quote early, so the shell saw `rm -f '/.../Let` followed by garbage. Usually that just
fails. But an unquoted path with spaces can match the *wrong* file, and the project lost files this way before
(memory note "stat quoting bug"). All device deletes now go through one function that quotes correctly (7.2).

### 4.3 Storage roots

`adb._get_storage_path("SD card")` → `/storage/4A21-0000`; `"Internal shared storage"` → `/storage/emulated/0`.
Several formats name the same file, and converting between them is a common source of bugs:

| Format | Example | Used by |
|---|---|---|
| Absolute device path | `/storage/4A21-0000/Music/A/x.flac` | ADB, MediaStore `_data` |
| Storage + relative | `("SD card", ["Music","A"], "x.flac")` | `copy_file_to_device`, favorites plan |
| Key string | `SD card/Music/A/x.flac` | protection sets, `library_index.device_key` |

`tag_edit.device_target(path)` turns the first format into the second; `library_index.device_key(path)` turns it
into the third. Use these; don't write a new converter.

### 4.4 The device lies

The project's first rule, learned many times: **a command saying "done" is not evidence.** `adb push` has
exited non-zero on success. MTP has reported success on a zero-byte copy. A scan has returned 0 files because
USB hiccuped. So:

- After a copy, read the file back (size, and SHA-256 where the device has `sha256sum`). Chapter 7.3.
- If a scan says the device is empty, stop instead of "fixing" an empty library (`mk15_halt_gate`).
- Before deleting, check the file is what you think it is (chapter 7.2).

### Exercises

4.1. Write the shell-quoted form of `/sdcard/Music/Rock 'n' Roll/01.mp3` by hand, then check it with
`adb._shell_quote`.

4.2. Why is "check the size after copying" not enough on its own, and what does SHA-256 add?

---

## 5 The pipelines

### 5.1 The idea

A *pipeline* is a fixed order of *stages* (download, tag, transfer, audit, ...). There are two:

- **Spiral** (`spiral_orchestrator.py`, the default). `_STAGE_MATRIX[mode]` lists the stages for each button
  (`full`, `download`, `audit`, `reorganize`, `curate`). It runs up to three "revolutions"; each unlocks more
  genre sources (cheap and safe first, AI last).
- **Legacy** (`walkman_sync.WalkmanSyncAgent.run_sync()`), reachable only from **⚡ FULL PIPELINE**. It is the only
  path that still builds the streaming-history playlists. Since November 2026 it asks for confirmation and
  refuses to start while the Dry-run box is ticked, because it has no dry-run mode.

### 5.2 Curation tools

Each curation job is a standalone script (`walkman_desplinter.py`, `walkman_cover_fill.py`,
`walkman_album_normalize.py`, ...). They share one convention:

> **Dry run by default. Real changes only with `--execute`.**

They are run as subprocesses (`cli_runner.py run-tool`) so a crash or memory leak in one can't take down the
GUI or a long run.

**Remark.** The GUI's Tools panel has a button for each, usually as a pair: "(dry-run)" and "(EXECUTE)". When
you add a tool, add both.

### Exercises

5.1. Find `_STAGE_MATRIX` in `spiral_orchestrator.py`. Which stages does `curate` run that `full` doesn't?

5.2. Run `python src/cli_runner.py run-tool walkman_cover_fill.py --dry-run --limit 5` with the device connected.
What does it say it *would* do?

---

# Part III. Safety

## 6 Why the safety rules exist

### 6.1 The idea

The owner's library took months to curate, and some of it (favorites applied by roughly 18 hours of automated
tapping) is expensive to rebuild. A single wrong delete can't be undone from the PC. So the code is defensive
in ways that might look excessive until you know the history.

### 6.2 The incidents that shaped the code

| When | What happened | Rule it produced |
|---|---|---|
| 2026-09-06 | An audit was killed halfway through merging folders. Favorites protection existed, but at only 1 of the 4 places that moved files. | **A guard must cover every path that reaches the action.** Coverage bugs, not logic bugs, are the main danger. |
| 2026-09-07 | Overwriting a favorited FLAC deleted the old file *before* the new copy succeeded. The push failed, and the file was gone. | **Never destroy the original until the replacement is verified** (safe overwrite, 7.5). |
| until 2026-11-01 | The dedup guard that should have stopped deletes of "alternate versions" never actually ran. | **Test the guard, not just the code it guards.** The owner accepted the risk of past deletions. |
| 2026-11-29 | During planning work, a link from a temporary git worktree into `state/` caused `git worktree remove --force` to delete the real `state/`. Fully recovered from a Windows shadow copy. | **Never link real data into a throwaway folder; copy it.** |
| 2026-11-29 | Found during the Phase 1 audit: the "delete only once" log was never trimmed, so a path deleted once could never be deleted again, and the failure was reported as success. | Covered in 7.6. |

### 6.3 What changed in November 2026

The safety code had grown to 26 modules and about 11,000 lines (`mk34_*` to `mk39_*`, `mk15_*`). Many were never
called. Some were "ceremony": the app issuing itself permission tokens, or several checks voting on whether a
copy worked. That ceremony had caused two outages, one of them a 100% transfer failure across 1,963 albums. Phase 1
removed about 6,900 lines and kept the guards that protect real deletes, copies and tag writes. Chapter 7 is
what is left, and all of it matters.

---

## 7 The guarded paths

There is exactly one approved way to do each dangerous thing:

| To do this | Use this | Never this |
|---|---|---|
| Delete a file on the device | `device_delete.delete(...)` | `adb shell rm`, `_rm_f`, Explorer deletes |
| Copy a file to the device | `mtp_transfer.copy_file_to_device` / `adb_transfer.copy_file_to_device` | raw `adb push` |
| Replace a file on the device | `copy_file_to_device(..., overwrite=True)` | delete then push |
| Check a copy | `mk37_wiring._verify_on_device` (through `transfer_via_legacy_with_quorum`) | trusting the exit code |
| Write tags | mutagen, inside the gate's rules (7.4) | anything that bypasses `mk39_tag_write_gate` |

### 7.1 The pattern

Every guard has the same shape:

```
   request ──▶ [ is this allowed? ] ──no──▶ refuse + log why
                       │ yes
                       ▼
               [ do it, with a way back ]  (soft delete / sidecar copy)
                       │
                       ▼
               [ check it really happened ] ──no──▶ report failure (never "success")
                       │ yes
                       ▼
                   journal it
```

### 7.2 Deleting: `device_delete.delete`

```python
def delete(path, *, reason, hard=False, allow_protected=False) -> bool
```

**Step 1: refuse what's never right.** The path must be a *file* under a storage root (regex
`^(/storage/emulated/0|/sdcard|/storage/[^/]+)/(.+)$`), contain no `..`, and not be a directory.

**Step 2: refuse what's protected.** Favorited, playlisted or just-written files are refused unless the caller
passes `allow_protected=True`. Only a few tools may: those that delete a favorite on purpose and re-star the
replacement (`walkman_fav_upgrade`, `mislabel_redownload`), and moves where the copy is already verified.

**Step 3: soft by default.** `hard=False` moves the file into `<root>/Music/.deleted/<same sub-path>`, so it can be
restored by hand. `hard=True` is a real `rm -f`, for one file only.

**Step 4: one shell command that checks before acting.**

```sh
if [ -d P ]; then echo IS_DIR
elif [ ! -e P ]; then echo ABSENT
else mkdir -p D && mv -f P D/ && echo DEL_OK; fi
```

The function returns `True` only on `DEL_OK` (or `ABSENT`: already gone is fine). It never raises, so a caller in a
loop can't be crashed by one bad file.

**Step 5: journal.** Every attempt, refused or not, is one line in `state/device_delete_journal.jsonl`.

**Example (from the on-device check, 2026-11-29).** Three attempts and their journal lines:

```json
{"path": ".../Music/_claude_device_check/claude_ping.bin", "mode": "soft", "result": "DEL_OK"}
{"path": ".../Music/.deleted/_claude_device_check/claude_ping.bin", "mode": "soft",
 "result": "refused", "why": "already in .deleted/ (pass hard=True)"}
{"path": ".../Music/_claude_device_check", "mode": "hard", "result": "IS_DIR"}
```

**Remark: why soft by default.** `device_scrub` used to hard-delete "zero-byte stubs". But the device's `stat` has
misreported real tracks as 0 bytes, so a "stub" could be a real song. Soft deletes make that mistake recoverable.

**Accepted exceptions.** Windows MTP deletes (the no-ADB fallback), the deep-clean batch deletes (one ADB
session for hundreds of files, already filtered by the dedup plan's protection) and internal temp-file cleanup
don't go through `device_delete`. `docs/planning/phase1_audit.md` lists each with its reason.

### 7.3 Checking a copy: `_verify_on_device`

After a copy, one device command reads the size and, if the device has the tool, the SHA-256:

```sh
stat -c %s P && (sha256sum -b P 2>/dev/null || echo NOSHA)
```

The result is one of: `SHA256` (size and hash match), `SIZE` (size matches, no hash tool), `MISMATCH`,
`ABSENT`, `ERROR`. Only the first two count as success.

**Worked example: why the storage matters.** Before November 2026, verification always looked on the SD card.
A song copied to internal storage was then "checked" at `/storage/4A21-0000/Music/...`, where it isn't, and
came back `ABSENT`: a false failure. Worse, if an older copy *was* on the SD card, the check could pass for a
copy that had actually failed. The fix: verify on the storage the copy went to (`storage_name`).

**Remark: why not the old "trust quorum"?** It had several checkers vote on whether a copy worked. When
the votes were weighed wrong, every transfer failed. A size check plus a hash is simpler and stronger: a hash
match is mathematical evidence, not a vote.

### 7.4 Writing tags: the gate

`mk39_tag_write_gate` patches `mutagen.FileType.save`, so **every tag save in the process** goes through
`gated_save_check`. Its rules:

- Writes to *semantic* fields (genre, year, artist, ...) outside a "mediation" context are refused. This came
  from an incident where automatic genre guesses turned hundreds of tracks into "Afrobeats".
- Files under the system temp folder, the download folder, or a `.walkman_tmp` folder are *local preparation*
  and pass. The device copy is replaced later by a verified push.

So the safe way to change a device file's tags is: copy it to a temp folder, edit there, push it back
(chapter 10). The gate allows it, and the device only changes once the push is verified.

**Two more tag rules** (from the owner, not the gate):

- **Genre is fill-only.** Automatic passes only fill an empty or "Unknown" genre; they never overwrite one. The
  hand-edit sheet has an "Overwrite existing genre" box, **off by default**.
- **MP3 stays ID3 v2.3** (chapter 2).

### 7.5 Replacing a file: safe overwrite

`copy_file_to_device(..., overwrite=True)` never deletes first:

1. Push to `<name>.__ovwtmp` (a sidecar) next to the original.
2. Verify the sidecar.
3. Only then remove the original and rename the sidecar into place.

If step 1 or 2 fails, the original is untouched and only a stale sidecar is left.

### 7.6 Doing something once: the idempotency log

`mk37_wiring.idempotent_destructive_op` records each destructive operation in `state/.mk37_idempotency.jsonl`,
so a retried run doesn't repeat it. The operation ID is derived from the path.

**The bug (fixed 2026-11-29).** The startup purge couldn't parse the log's line format
(`<timestamp> OPERATION_EXECUTED {json}`), so nothing was ever removed. Since IDs come from paths, *any* later file
at the same path was skipped as "already done" and reported as a success. Now records older than 7 days are
purged at startup, and the log lives in `state/` instead of whatever folder the app was launched from.

### 7.7 Stopping on nonsense: the halt gate

`mk15_halt_gate` stops a run before its first destructive stage if the device inventory comes back with 0 files.
An empty scan almost always means USB trouble, not an empty Walkman.

### 7.8 Checklist for any new code that changes the device

1. Does every path to the action go through the guard (7.2 to 7.5)? Search for every caller.
2. Is there a dry run, and is it the default?
3. Is the change recoverable (soft delete, sidecar), or verified before the point of no return?
4. Is a failure reported as a failure? (Grep your code for `return True` inside an `except`.)
5. Does it skip favorited and playlisted files, or deliberately handle them?
6. Is there a test that runs the guard with the device mocked?

### Exercises

7.1. In `tests/test_device_delete.py`, find the test for a path with `..`. Write one more refusing
`/storage/emulated/0/Music` (a directory, not a file). What does the device command print?

7.2. Suppose `sha256sum` is missing on a device. What does `_verify_on_device` return for a good copy? For a copy
that's one byte short?

7.3. Why does the safe overwrite remove the original *after* verifying the sidecar, and not before pushing?

---

# Part IV. Knowing the library

## 8 Reading audio quality without copying files

### 8.1 The idea

The old "Lossless" page assumed every `.flac` was high resolution. It wasn't. To show real quality (bit depth and
sample rate), you must read each file's header. Copying 11,701 files (hundreds of GB) to the PC to read a few bytes
each would take hours. Instead, read only the **first 512 KB** of each file over ADB.

### 8.2 Why the start of the file is enough

Audio files put their description at the front:

```
FLAC file:  "fLaC" | STREAMINFO block (34 bytes) | other blocks (tags, PICTURE = cover) | audio frames ...
             ^ bytes 0-3       ^ bytes 8-41            ^ usually within the first ~200 KB
```

STREAMINFO holds the sample rate, channel count and bit depth. The tags and the cover come next. So the first
512 KB contains everything except the audio.

### 8.3 Decoding STREAMINFO by hand, step by step

mutagen (the audio library) refuses a FLAC whose cover runs past the end of our 512 KB cut, so the scanner
reads STREAMINFO itself. The layout after the 10 bytes of block and frame sizes is one 64-bit big-endian number:

```
 20 bits sample rate | 3 bits (channels - 1) | 5 bits (bits per sample - 1) | 36 bits total samples
```

```python
x = int.from_bytes(b[18:26], "big")
rate = x >> 44                        # top 20 bits
bits = ((x >> 36) & 0x1F) + 1         # next 5 bits after the 3 channel bits
```

**Worked example.** A 24-bit / 96 kHz stereo file:

- Sample rate 96,000 = binary `0001 0111 0111 0000 0000` (20 bits).
- Channels: 2, stored as 1 = `001`.
- Bits per sample: 24, stored as 23 = `10111`.

So the top 28 bits of `x` are `00010111011100000000 001 10111`. Shifting right by 44 keeps the first 20 bits:
96,000. Shifting right by 36 and masking with `0x1F` keeps the 5 bits `10111` = 23, plus 1 = **24**.

The same loop walks the following metadata blocks. Each starts with 4 bytes: 1 "last block" bit, a 7-bit type
(6 = PICTURE) and a 24-bit length. Finding type 6 means the file has a cover, even if the cover itself is cut off.

### 8.4 Timing: is it worth it?

The plan's rule was to time 200 files before committing to all 11,701:

| Head size | Time for 200 files | Per file | Whole library | Covers detected correctly |
|---|---|---|---|---|
| 512 KB | 12 s | 0.06 s | ~11 min | yes (7 of 200 really have none) |
| 64 KB | 8 s | 0.04 s | ~8 min | no (46 of 200 wrongly "no cover") |

512 KB costs 3 more minutes once and gets covers right, so it stayed.

### 8.5 Making rescans cheap: incremental scanning

A rescan should only read files that changed. Android's media index already knows each file's size (`_size`) and
modified time (`date_modified`), and `walkman_tree_gen.py` saves both in the snapshot. The scanner then reads a
file only if:

```
not cached  OR  cached.size != snapshot._size  OR  cached.mtime != snapshot.date_modified
```

So the cost of a rescan is `T ≈ 0.06 s × (number of changed files)`.

**Example.** First full scan: 11,501 files read, about 11 minutes. The next run (one cover per album still
missing): 3,867 files, 291 s. The run after that: **0 files, under a second.**

**Remark.** Android 9's media index calls the column `_size`. The first attempt asked for `size` and the query
failed with `no such column`. Check column names against the real device.

### 8.6 Where the results go

The results go into a new table in the existing SQLite database (`state/.sync_state.db`), not a new file:

```sql
CREATE TABLE IF NOT EXISTS media_info (
    path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER,
    codec TEXT, bits INTEGER, rate INTEGER, bitrate INTEGER,
    has_art INTEGER, scanned_at INTEGER);
```

`sync_state.save_media_info(rows)` and `sync_state.load_media_info()` open their own connection, so reading it
never triggers `sync_state.open_db()`'s migrations and crash recovery.

`library_index.load()` joins the snapshot with this table by path. The Hi-Res rule:

```python
def is_hires(r):   # lossless AND above CD quality
    lossless = (r.get("codec") or r.get("ext","").lstrip(".")) in LOSSLESS
    return lossless and ((r.get("bits") or 0) > 16 or (r.get("rate") or 0) > 48000)
```

**Example (the real library, 2026-11-29).** Quality is known for 11,689 of 11,701 tracks.

| FLAC quality | Tracks |
|---|---|
| 16-bit / 44.1 kHz (CD) | 2,161 |
| 24 / 44.1 | 887 |
| 24 / 48 | 339 |
| 24 / 88.2 | 25 |
| 24 / 96 | 166 |
| 24 / 192 | 2 |
| **Hi-Res total** | **1,419** |

A spot check pulled four random whole files and read them on the PC. All four matched the scan (24/96, 16/44.1,
24/44.1 and MP3 128k).

**Remark (a bug found on the way).** The scanner had pointed at `src/walkman_snapshot.json` since the September
reorganisation, but the file lives in `state/`. So every run had exited with "snapshot not found". Nobody
noticed because nothing used its results. Rule from 3.1: paths come from `config`.

### 8.7 Album covers for the grid

While the head is on the PC, the scanner saves a 160-pixel JPEG of the cover, one per album folder, in
`state/thumbs/<hash of folder>.jpg`. Folders with no art get a `.none` marker so they aren't pulled again. Result:
3,360 covers, 507 folders without art.

### Exercises

8.1. Decode by hand: the 8 bytes at offset 18 of a FLAC are `0A C4 42 F0 00 ...`. What are the sample rate and bit
depth? (Answer in Appendix B.)

8.2. If you added 40 new albums of 12 tracks each, about how long would the next rescan take?

8.3. Why is a 24-bit / 44.1 kHz file counted as Hi-Res, but a 24-bit AAC file isn't?

---

## 9 The desktop app

### 9.1 The idea

`main.py` is a Tk/CustomTkinter app with a sidebar of pages. Since Phase 3 it has two modes:

- **Library mode** (the default): Overview, Search, All Songs, Albums, Artists, Hi-Res, Favorites & Playlists,
  Backup & Restore, Settings. Browsing pages that **never touch the device**: they read the snapshot, the
  `media_info` table, the favorites plan and the cached covers.
- **Operator mode**: all 20 pages, including every pipeline and curation tool.

The mode is remembered in `state/gui_prefs.json`.

### 9.2 Page anatomy

Each library page is a table (`ttk.Treeview`), a search box, and an **Inspector** panel on the right. Selecting a
song fills the inspector with `library_index.inspect(row, memberships)`: tags, format and quality, cover status,
storage, favorite, playlists, and the cassette colour the skin app will use. It also offers actions: Edit tags,
Add to playlist, Queue as favorite.

### 9.3 The album grid: drawing only what you can see

Drawing 3,991 album tiles with covers at once would be slow and memory-hungry. The grid computes which tiles are
visible and draws only those:

```
tile width  w = 180 px, tile height h = 230 px, columns c = floor(canvas width / w)
first visible index = floor(scroll_top / h) × c
last visible index  = (floor((scroll_top + canvas height) / h) + 1) × c
```

**Example.** Canvas 1,160 px wide → c = 6. Scrolled to y = 2,300 with a 750 px-tall view: first index
= floor(2300/230) × 6 = 60, last = (floor(3050/230)+1) × 6 = 84. So 24 tiles are drawn, not 3,991.

Covers load as tiles scroll into view and are cached.

### 9.4 Startup

Library pages build on first visit. The ~100 tool rows of Operator mode are built just after the window first
paints (`_ensure_tools`), or straight away if a tool page is opened first. Measured on 2026-11-29: the previous
version took 9 to 10 s to show; now about 7.6 s. The plan's target of under 3 s is **not met**. Most of the rest
is CustomTkinter drawing rounded widgets (chapter 16).

### Exercises

9.1. Add a column to the "Artists" page that shows how many of the artist's tracks are Hi-Res. Which two
functions in `library_index.py` do you change?

9.2. Why must library pages never call ADB? (Hint: memory note on concurrent sessions, and chapter 4.4.)

---

# Part V. Hands-on editing

## 10 Editing tags safely

### 10.1 The idea

The owner can now change a song's or an album's tags by hand. Each change is applied to a copy and
the device file is replaced only once that copy is verified.

### 10.2 The flow (`tag_edit.edit_on_device`)

```
 GUI tag sheet ──changes──▶ 1. adb pull  device file ──▶ temp folder copy
                            2. apply(changes) on the copy      (gate allows: temp folder)
                            3. copy_file_to_device(overwrite=True)   (sidecar + verify + swap, 7.5)
                            4. _verify_on_device → SHA256 / SIZE     (7.3)
                            5. log "OK (SHA256)" or "VERIFY FAILED"
```

`apply()` enforces the rules:

- only fields the user actually changed are written (the form starts from the snapshot values),
- genre: fill-only unless `overwrite_genre=True`,
- MP3 saved as ID3 v2.3,
- a new cover goes through `cover_art` (PNG in → baseline JPEG ≤500 px out).

Album edits apply the shared fields (artist, album, album artist, year, genre, disc) to every track, and can
renumber tracks 1..N in the current order (`tag_edit.album_changes`).

**Example (the round-trip test, 2026-11-29).** A generated 3-second FLAC was pushed to a test folder, its title
changed from "Before" to "After" and a genre filled. The device copy then matched the edited file by SHA-256:
`[TagEdit] OK (SHA256) ...: {'title': 'After', 'genre': 'Jazz'}`. The test file was then hard-deleted through
`device_delete`. The Sony player shows the change after its own "Update database" rescan, which the owner runs
on the Walkman.

### 10.3 The lookup picker

"Look up..." asks Deezer and MusicBrainz for matching releases and shows them in a list: artist, album, year,
genre, track count. **Nothing is applied automatically.** Picking a row fills the form, and the cover is fetched
from the release's art (Deezer, or the Cover Art Archive for MusicBrainz). The user still presses Save.

**Remark: why not apply the best match automatically?** The genre incident in 7.4. Automatic guesses are how wrong
data spreads across hundreds of files. A person choosing from a list is the "mediation".

### Exercises

10.1. Read `tests/test_tag_edit.py::test_edit_keeps_genre_unless_asked`. Change it to check that an empty genre
*is* filled without the overwrite flag.

10.2. What would go wrong if `edit_on_device` edited the file in `state/media_cache/` instead of a temp folder?

---

## 11 Playlists and favorites

### 11.1 The idea

The player's database can't be written, so both are driven from one file on the PC,
`state/favorites_playlists_plan.json`:

```json
{ "favorites": { "resolved": [ {"artist": "...", "title": "...",
                                 "device": {"storage": "SD card", "parts": ["Music","A"],
                                            "filename": "01.flac"}} ] },
  "playlists": { "Chill": { "resolved": [ ... same entries, in order ... ] } } }
```

Three tools read it:

| Tool | Uses the plan to |
|---|---|
| `walkman_playlist_import.py` | write each playlist as an `.m3u8` file the player imports on rescan |
| `walkman_favplaylist_apply.py` | tap the star on each favorite (UI automation; checks first, because the star is a toggle) |
| `walkman_dedup` and `device_delete` | protect every listed file from deletion |

### 11.2 The editors (`plan_edit.py`)

The playlist editor opens a playlist from the plan and lets you add songs, reorder them, move one to the top,
remove one, and remove repeats. Save writes the plan (keeping a `.bak`). "Save + send" also pushes the `.m3u8`.

A playlist file is just relative paths:

```
#EXTM3U
B/2.mp3
A/1.flac
```

"Queue as favorite" adds the song to the plan, and the next favorites run stars it. "Remove from favorites queue"
only removes it from the plan. **The favorites run never un-stars a song**, so a star already on the device stays
until it's tapped off on the Walkman. The GUI says this.

### Exercises

11.1. Why does the favorites tool check the star before tapping it?

11.2. A playlist entry points to a file that was later moved to a new folder. What will the player show, and what
would you change in the plan?

---

# Part VI. The device skin

## 12 The Walkman Skin app

### 12.1 The idea

A small Android app (`android/walkman_skin/`) that shows the playing song as a translucent cassette tinted with
the album's colours. The reels turn and the tape winds from one reel to the other as the song plays. It controls
the Sony player rather than playing music itself.

**Why an app and not a theme?** Re-skinning the Sony player needs a system-signed overlay on Android 9, which
isn't possible without root. A separate app that reads the player's media session is fully reversible
(`adb uninstall`).

### 12.2 How it gets the song

Android lets an app with *notification access* see other apps' media sessions. `SonyListener` exists only to hold
that permission, and `MainActivity` registers for the Sony session's updates (title, artist, album, cover,
duration, playing or paused).

### 12.3 The clock (milestone M3)

The Sony session reports position 0 at all times. So the app keeps its own clock:

```
on every update:
    if the song changed:          clock = 0
    if we were playing:           clock += now - last_update
    last_update = now
    playing = (state == PLAYING)
    if the player reports a real position > 0: clock = that position   (it wins)
```

Between updates the view computes `position = clock + (playing ? now - last_update : 0)`.

**Limitation.** If you seek inside the Sony app, the skin can't know, and its tape position is off until the next
song.

### 12.4 Reel physics

A real cassette's tape moves past the head at a constant speed `v`. A reel's turning speed is `ω = v / r`,
where `r` is the radius of the tape wound on it. So the nearly empty reel spins fast and the full one slowly.

```
progress p = position / duration
left pack radius  rL = rmin + (rmax - rmin) × (1 - p)
right pack radius rR = rmin + (rmax - rmin) × p
each frame: angleL += dt × spin × v / rL ;  angleR += dt × spin × v / rR
```

`spin` eases from 1 to 0 over about 300 ms on pause, so the reels coast to a stop.

**Worked example.** Halfway through a song, p = 0.5, so both packs have the same radius and turn at the same
speed. At 90%, with rmin = 12 px and rmax = 60 px: rL = 12 + 48 × 0.1 = 16.8 px and rR = 12 + 48 × 0.9 = 55.2 px.
The left reel turns 55.2 / 16.8 ≈ **3.3 times faster** than the right.

If a track reports no duration, the packs stay even and the reels just spin.

### 12.5 One album, one look, on both screens

Each album gets a fixed shell translucency, picked "randomly" but the same every time:

```java
Random rnd = new Random(albumKey.hashCode());          // albumKey = "artist|album"
shellAlpha = 0.66f + rnd.nextFloat() * (0.90f - 0.66f);
```

The PC's inspector shows the same value. `library_index.cassette_identity` re-implements Java's
`String.hashCode` and the first step of `java.util.Random` in Python:

```python
h = 0
for each UTF-16 unit u of s:  h = (31*h + u) mod 2^32     # then read as a signed 32-bit int
seed = (h XOR 0x5DEECE66D) mod 2^48
seed = (seed × 0x5DEECE66D + 0xB) mod 2^48
nextFloat = (seed >> 24) / 2^24
```

The test checks it against known Java values: `"hello".hashCode() == 99162322` and
`new Random(42).nextFloat() == 0.7275637`.

The tint is the most saturated mid-bright pixel of the cover shrunk to 24×24 (or the average colour for a washed-out
cover). Android's and Pillow's image shrinking differ slightly, so the PC's tint can be a near neighbour of the app's.

### 12.6 What the PC tells the app (milestone M4)

The session doesn't say whether a song is Hi-Res, a favorite, or in a playlist. `walkman_skin_index.py` builds
`{"artist|title": {"q": "FLAC 24/96", "hr": true, "fav": false, "pl": ["Chill"]}}` for every track and pushes it
to `/sdcard/Android/data/com.feisalk.walkmanskin/files/index.json`. An app can read its own folder there without
any storage permission. The app shows an HR badge, a star and an "In: ..." line from it.

### 12.7 Building and installing

There's no Gradle. `python android/walkman_skin/build.py` runs the Android SDK tools directly: `aapt2` (manifest)
→ `javac` (Java 8 bytecode) → `d8` (dex) → `zipalign` → `apksigner`, signed with the stable `debug.keystore`. Then:

```
adb install -r android/walkman_skin/build/walkman_skin.apk
adb shell cmd notification allow_listener com.feisalk.walkmanskin/.SonyListener
```

M5 polish: the colour crossfades over 400 ms on an album change, a soft sheen sweeps the shell while playing,
about 1 in 7 albums get seeded glitter, and the gloss shifts with device tilt.

### Exercises

12.1. A 4-minute song is paused at 1:00 for 10 minutes, then resumed. Walk through the clock rules. What does the
skin show at 1:30 of real play?

12.2. Compute `cassette_identity("Sade|Love Deluxe")` in Python, then add a log line to `CassetteView` and compare
on the device.

---

# Part VII. Working on the project

## 13 Testing

### 13.1 The idea

There are about 1,500 tests. **The suite is not green**: about 647 tests fail and 28 error, and they did before
November 2026 (old script-style tests, tests for deleted features, network tests). So the rule is not "all
green" but:

> **No new failures compared with the last baseline.**

### 13.2 How to run it

Run each test file in its own process with a time limit. One bad file can hang or pollute the others (one test
used to talk to the real device over MTP when it was imported):

```
python tests/run_per_file.py . results.json             # per-file pytest, 300 s limit each, JUnit XML
python tests/compare_runs.py results.json baseline.json # NEW run first, then the baseline
```

`compare_runs.py` prints the totals and every `NEW FAIL` / `NOW PASSES` line. The argument order matters: swapped,
a regression shows up as "NOW PASSES".

**Fence off the device.** Set `ANDROID_SERIAL` to a fake serial while testing, so a test that forgot a mock fails
instead of touching the Walkman:

```powershell
$env:ANDROID_SERIAL = 'no-device-during-tests'
```

### 13.3 Writing a test for device code

Mock `adb_transfer._adb_cmd` and check the command string. From `tests/test_transfer_verify.py`:

```python
def test_internal_storage_path(song, device):
    p, h = song
    device["out"] = f"5000\n{h}\n"                 # what the fake device "prints"
    assert w._verify_on_device(str(p), "Music/A/01 Song.flac",
                               storage_name="Internal shared storage") == "SHA256"
    assert "'/storage/emulated/0/Music/A/01 Song.flac'" in device["cmds"][0]
```

Then test once on the real device with a **generated test file in a test folder**, never with the owner's music,
and clean it up through `device_delete`.

---

## 14 How to extend the system

### 14.1 Add a curation tool

1. Write `src/walkman_<name>.py` with `--execute` (dry run is the default) and a `--limit`.
2. Deletes through `device_delete`; copies through `copy_file_to_device`; skip protected files.
3. Add it to `_RUN_TOOL_OK` in `cli_runner.py`.
4. Add a dry-run and an EXECUTE button in `main.py`'s `_build_tools_panel`.
5. Add a test with ADB mocked. Run it once for real with `--limit 1`.

### 14.2 Add a fact to the library (say, "has lyrics")

1. Add a column: put it in the `media_info` `CREATE TABLE` and add an `ALTER TABLE ... ADD COLUMN` (existing
   databases already have the table), then add the name to `sync_state.MEDIA_COLS`.
2. Fill it in `walkman_tag_scan.scan_track` / `_media_row`.
3. Copy it in `library_index.load()` and show it in `inspect()`.
4. Rescan with `--full` once.

### 14.3 Add a GUI page

1. Add the name to `NAV` (and to `LIBRARY_MODE_PAGES` if browsers should see it).
2. For a table page, add `(columns, view_function)` to `LIBRARY_VIEWS`. The page builds itself on first visit.
3. Keep it read-only. Anything that writes to the device needs a confirmation dialog and a guarded path.

### 14.4 Anything that writes to the device

Go through the checklist in 7.8 before writing code. Then plan: `docs/planning/`, the `planning-with-files`
notes, and the `ponytail` rule: reuse what exists and write the least code that works.

---

## 15 Decisions and their reasons

| Decision | Alternatives considered | Why this one |
|---|---|---|
| One `device_delete`, soft by default | Keep ~20 delete functions, each with its own checks | Coverage was the recurring bug; one path is checkable. Soft makes mistakes recoverable. |
| Size + SHA-256 instead of the trust quorum | Fix the vote weights | A hash is proof; the vote caused a 100% outage. ~60 lines replaced ~1,200. |
| Delete the capability-token layer | Keep it | It guarded against "code that bypasses walkman_sync", which code review covers; its token expiring blocked 2,688 transfers. |
| Read 512 KB heads, not whole files | Pull every file; or trust the extension | Whole files: hours. The extension can't tell 16-bit from 24-bit. |
| SQLite table in the existing DB | A new JSON file | Incremental updates and joins; one database to back up. |
| Header cache keyed by MediaStore size + mtime | Hash every file | Hashing needs the whole file; size + mtime changes whenever the file does. |
| Album grid draws only visible tiles | Draw all 3,991 | Speed and memory. |
| Tag edits on a temp copy + safe push | Edit tags on the device in place | No tool edits tags on an Android device safely in place; the temp copy also satisfies the tag gate. |
| Playlists/favorites edited in the plan file | Write the player's database | Impossible without root; the plan already feeds three tools. |
| Free sources only; hi-res source parked | Qobuz/Tidal accounts | The owner's rule. A 100-album test found 1 album free, legal and real on Bandcamp. |
| Skin as a separate app | Theme the Sony player | Theming needs a system signature (impossible unrooted). |
| Self-clocked position | Use the session position | The Sony session reports 0. |
| Gradle-free Android build | Gradle + AndroidX | No network or build system needed; framework APIs only. |
| Genre fill-only; manual override off by default | Overwrite with "better" genres | Overwriting spread wrong genres across hundreds of tracks once. |

---

## 16 Known limits and open items (2026-11-29)

| Item | Status | Next step |
|---|---|---|
| GUI startup ~7.6 s (target 3 s) | Open | Replace CustomTkinter rounded widgets in the dock and Overview with plain Tk. |
| Skin seen on screen | Not yet: the Walkman is PIN-locked | Owner unlocks, opens "Walkman Skin", plays a song. |
| Tag edit shown in the Sony player | Needs the player's "Update database" | Owner runs it after an edit. |
| Seek in the Sony app | The skin can't see it | Accept, or find a position source. |
| Favorites can't be removed by the tool | By design (the star is a toggle) | Un-star on the device. |
| "MP3 320" download format drops the embedded cover (`ffmpeg -vn`) | Found, not fixed | Map the picture stream, or rely on the cover-fill stage. |
| 18 FLACs with unreadable headers | Listed by the scan | Check them with `duration_verify` / re-download. |
| ~650 old failing tests | Unchanged | Delete tests for deleted features; convert script-style tests. |
| 14 `src/` modules not reachable from the app | Listed in `phase1_audit.md` | Check whether anyone runs them by hand before removing. |
| Hi-res downloads | Parked by the free-only rule | If the rule changes: a Qobuz/Tidal account through the existing streamrip path. |

---

## Appendix A. Glossary

| Term | Meaning |
|---|---|
| **ADB** | Android Debug Bridge: runs commands on, and copies files to and from, an Android device over USB. |
| **MTP** | Media Transfer Protocol: Windows' Explorer-style device access. Slow and unreliable here; fallback only. |
| **MediaStore** | Android's index of media files (`content://media/...`). Has `_data` (path), `_size`, `date_modified`, basic tags. |
| **Sony player** | `com.sony.walkman.highresmediaplayer`, with its own private database and tag reader. |
| **Snapshot** | `state/walkman_snapshot.json`: the MediaStore listing, refreshed by `walkman_tree_gen.py`. |
| **media_info** | SQLite table of header facts per device file (chapter 8). |
| **Soft delete** | Move into `Music/.deleted/<same path>` instead of removing. |
| **Safe overwrite** | Push to a sidecar, verify, then swap (7.5). |
| **Protected file** | Favorited, playlisted, or just written this session; deletes refuse it by default. |
| **Plan file** | `state/favorites_playlists_plan.json`, the source of truth for playlists and favorites. |
| **Spiral / legacy** | The two pipelines (chapter 5). |
| **Dry run** | A run that reports what it would do and changes nothing. The default for every tool. |
| **Hi-Res** | Lossless and over 16-bit or over 48 kHz. |
| **ID3 v2.3 / v2.4** | MP3 tag versions; the Walkman reads only v2.3. |
| **STREAMINFO** | The 34-byte FLAC block with sample rate, channels and bit depth. |
| **Mediation** | A context in which the tag gate permits semantic tag writes; a human choosing a value counts. |
| **ponytail / planning-with-files** | The two working methods in `CLAUDE.md`: write the least code that works; keep plans and findings on disk. |

## Appendix B. Answers to selected exercises

**2.2.** The copy is a new file to the player, so it has no star. The original is gone, so its star is gone too.
Safer: move the file (`mv`, which keeps the star after a rescan) and verify, or queue the new file in the
favorites plan so it gets re-starred.

**4.1.** `'/sdcard/Music/Rock '\''n'\'' Roll/01.mp3'`. Each `'` becomes `'\''`: close the quote, an escaped quote,
reopen the quote.

**7.2.** A good copy returns `SIZE`. A copy that's one byte short returns `MISMATCH`, because the size check catches it.
A copy that's the right size but corrupted would also return `SIZE`, which is why the hash is preferred when
available.

**7.3.** If the original were removed first and the push then failed, nothing would be left. This is exactly the
2026-09-07 incident.

**8.1.** `0A C4 42 F0` as bits: `0000 1010 1100 0100 0100 | 001 | 01111 | ...`. The first 20 bits are `0x0AC44` =
44,100 Hz. The 3 channel bits are `001` = 2 channels. The 5 bits-per-sample bits are `01111` = 15, plus 1 = **16-bit**.
So: CD quality, 16/44.1.

**8.2.** 480 new files × 0.06 s ≈ 29 s, plus up to 40 cover pulls (one per new album folder; already included if
the album's first track is among the 480).

**8.3.** Hi-Res here means lossless audio above CD quality. AAC is lossy: a 24-bit label on lossy audio doesn't
carry 24-bit detail, so `is_hires` requires a lossless codec first.

**12.1.** Playing from 0:00 to 1:00 adds 60 s. During the pause nothing is added (playing is false). Each later
update adds only time spent playing. After 30 s of further play the clock reads 1:30: correct, *as long as* the
pause and resume reached the app as session updates.
