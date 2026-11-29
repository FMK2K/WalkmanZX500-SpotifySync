# Walkman Studio vs SpotifyTuner — comparison

Date: 2026-11-29. Read-only comparison, no code changed.

**Sources**
- Theirs: [Jhay-EL/Walkman-Studio](https://github.com/Jhay-EL/Walkman-Studio), README for v3.1.2. The source itself was
  studied earlier, at commit `142b925` (see `findings.md`, "Walkman-Studio GUI study", 2026-11-01).
- Ours:
  - All ~120 `src/` module summaries, plus the GUI (`src/main.py`).
  - The newer parity modules (`device_media`, `library_index`, `walkman_backup`, `format_target`).
  - Spot checks of tagging, artwork, lyrics, playlists and dedup.
  - Not every line of every module was read.

**Context:** our current GUI is already modelled on Walkman Studio. Task 49 (`docs/planning/gui_studio_redesign.md`)
copied their colours and sidebar layout into customtkinter, and added a player, lyrics, trim, backup and a library
browser. That work is built but uncommitted, and the full test-suite comparison has not been run.

---

## 1. The basic difference

| | **Walkman Studio** | **Ours** |
|---|---|---|
| What it is | A manual library manager on macOS (Swift/SwiftUI), where you act on one item at a time | An automated curation pipeline on Windows (Python, ~120 modules, 109 test files) |
| Devices | Many models: classic Sony players over USB storage, plus Android Walkmans | Only the ZX507, over ADB/MTP |
| Where music comes from | Files you already own | Spotify: your account data, links, streaming history, then downloads |
| Size of library it's built for | A few hundred albums, curated by hand | 11,841 tracks, with batch passes that fix thousands of files at once |

## 2. Features both have

| Area | Theirs | Ours | Which is better |
|---|---|---|---|
| **Device-safe tags** | ID3v2.3 (UTF-16) for MP3, Vorbis for FLAC | ID3v2.3 everywhere, plus a single gate that every tag write must pass (`mk39_tag_write_gate`) | Ours is more locked down; theirs covers more formats and devices. |
| **Cover art** | Plain JPEG up to 800×800, MusicBrainz/Cover Art Archive lookup, writes `folder.jpg` | Plain JPEG up to 500px (`cover_art.py`), Deezer lookup, embeds art into each file (`walkman_cover_fill.py`) | Ours is tested on the device: the Sony player shows embedded art only, so `folder.jpg` does nothing on an Android Walkman. Their lookup UI is much nicer (drag-and-drop, manual search). |
| **Playlists** | `.m3u8` editor: multi-select, reorder, move to top, remove repeats within a playlist | `.m3u8` generated in bulk from Spotify (3,214 entries) plus favorites applied by UI automation | Ours scales; theirs lets you edit. We have no way to hand-edit a playlist, and they have nothing for favorites. |
| **Duplicates** | Exact-album or cross-album matching within one storage partition, keeps the highest quality | Matches across internal storage and SD, picks the best format, keeps a journal and a recoverable `.deleted` folder, plus tools that merge split and deluxe albums | Ours goes much deeper. The cost is complexity, and that complexity hid the bug where the dedup guard never worked (fixed 2026-11-01). Theirs is simpler and harder to get wrong. |
| **Lyrics** | LRCLIB with Lyrics.ovh as fallback, timing alignment for pregaps, a built-in `.lrc` editor, karaoke display | LRCLIB only, saved as an `.lrc` sidecar file, format checked against the device's own lyrics code (`Lyrics.java`) | Theirs has more features. Ours is the only one checked against what the device actually reads. |
| **Format conversion** | FFmpeg queue with presets (bit-perfect copy, FLAC 16/44.1 and 24/96, MP3 320) | Format picker on downloads (`format_target.py`): checks the real file, never converts lossy to FLAC, shows requested vs delivered | Theirs is a general converter. Ours is honest about what was actually delivered, but has no working hi-res source (Qobuz login is still rejected). |
| **Backup** | Whole library or chosen albums, optional AES-256 encryption, checks space before restoring | Playlists or full library; resumable; restore only adds files the device is missing | Theirs has more features. Ours can't overwrite or delete on restore. Ours has no encryption and no per-album selection. |
| **Library browser** | Album artwork grid, artists list with cached photos, a true Hi-Res (24-bit) view, fast local database | Text tables built from a saved device snapshot (`library_index.py`) | Theirs is much better here. Our "Lossless" page means "the file ends in .flac", because the snapshot has no bit depth. |
| **Player** | Fullscreen with background artwork and karaoke lyrics | Plays through ffplay on the PC, with no seek and no now-playing screen | Theirs is a real player. **But we have the on-device cassette skin**, which they have nothing like. |
| **Trim** | Waveform editor with millisecond steps, fades, gain, swap/mono channels | Two text boxes (start and end time) passed to ffmpeg | Theirs is much better. |
| **Filenames** | Cleans names for FAT32/exFAT, removes macOS hidden files, unmounts cleanly | `walkman_filename_sanitizer.py` | Roughly equal. |
| **GUI** | Native SwiftUI, compact 1200×660 window, side inspector panel, artwork everywhere | Their colours in customtkinter, but it behaves like an operator's console: 88 tool buttons on sidebar pages, a dock with the live log, ~10 s to start, no artwork in the library views | Theirs is built for browsing. Ours puts every pipeline stage on screen and keeps the live log visible during long runs. |

## 3. Only we have

- **Getting music:**
  - Spotify sourcing: Web API with a scrape fallback, offline account data, streaming history, paste-a-link sync.
  - Multi-provider downloads (streamrip/Deezer, yt-dlp, a web agent).
  - Album completeness, and catalog fill for artists you follow.
- **Checking it:**
  - AI genre tagging (Gemini/Groq) plus a genre co-occurrence graph.
  - AcoustID fingerprint checks, and a duration check that finds mislabelled files and re-downloads them.
- **Device upkeep:**
  - Moving albums between SD and internal storage to balance space.
  - Telling the Sony app to refresh its database.
  - Splitting and normalising albums, with track-number tag fixes.
- **Safety and tooling:**
  - The safety layers (MK34–39): quarantine, a transaction journal, transport circuit breakers, plans tried as
    dry-runs before anything destructive.
  - A headless CLI, plus Windows-specific plumbing (MTP fallback, auto-dismissing shell dialogs).
- **Android:** the companion app with the album-reactive cassette (`android/walkman_skin/`).

## 4. Only they have

- **Tag editing:** an editor for one song or a whole album, with MusicBrainz lookup and renumbering. This is our
  biggest gap in hands-on control; we only tag in bulk, automatically.
- **SenseMe:** 12-Tone mood analysis. We decided not to port it, because it targets classic Sony players and its
  local player, not Android Walkmans.
- **Interactive editors and backup options:**
  - The waveform trim studio and the playlist editor (both above).
  - Encrypted backups, and per-album backups.
- **Library and routing:**
  - A library on the computer itself, not just a view of the device.
  - Routing to a `/LEARNING` folder, and duplicate checks before a transfer.
- **Polish:** packaged releases (DMG files, checksums, in-app updater), many supported device models, and a polished
  native interface.

## 5. Where each one is weak

- **Theirs:**
  - Everything is manual, so it can't do the batch curation that has been our main work.
  - No favorites support and no on-device integration.
  - macOS only, and it relies on the player showing up as USB storage.
- **Ours:**
  - The GUI shows our internals rather than how people browse music.
  - No hand-editing (tags, playlists, waveform).
  - The safety layers cost a lot of complexity and have hidden real bugs.
  - Windows and ZX507 only, and not packaged for anyone else.

## 6. Most worth borrowing

1. A hand-edit tag sheet with MusicBrainz lookup.
2. Artwork grids in the library pages (we already embed the art in the files).
3. Real bit-depth and sample-rate data, so the Hi-Res view is accurate.
