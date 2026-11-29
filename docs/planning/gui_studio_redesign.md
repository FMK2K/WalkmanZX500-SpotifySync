# GUI Studio Redesign + Download Format Picker -- Plan

Status: SIGNED OFF 2026-11-01 with library browser added (Phase 5). No application code changed yet.
Reference: github.com/Jhay-EL/Walkman-Studio @142b925 (MIT, macOS SwiftUI). Design
reference only: nothing runs on Windows, so no code is copied.

## Goal
Make the app look and navigate like Walkman Studio, lose no existing feature, and add a
format choice to Spotify Link Sync.

## Constraints found
- GUI = src/main.py, Tkinter, 88 `_tool_btn` entries in 22 sections plus the main buttons.
- Tk cannot draw rounded corners natively, hence customtkinter (MIT, not yet installed).
- Handlers stay untouched: only widget construction moves. Existing `_tool_btn` /
  `_section_label` calls keep working and are routed to pages through a section->page map.
- Hi-res FLAC has NO working source today:
  - streamrip + Deezer free account: MP3 128 (the working path; Deezer FLAC needs paid plan)
  - Qobuz proxy timed out 2026-11-01; streamrip has no Qobuz login
  - monochrome-api.samidy.com answers at root, but audio needed Turnstile on 09-05
  - TIDAL session 401; qqdl unreachable; yt-dlp bot-blocked and lossy anyway
- Baseline before this work: 663 failures / 716 passes (2026-10-17 sandbox), so success =
  no NEW failures against a fresh baseline, not a green suite.

## Phase 1 -- Safety net
- Branch `gui-studio`. Record fresh test baseline.
- Snapshot every button label -> command from the current GUI into a test; the new GUI
  must expose all of them (this is the "still has all its features" proof).

## Phase 2 -- Theme and shell
- `src/ui_theme.py`: Studio tokens (#101114 / #18191D / #202126 / #DCE0E8 / #9BA0AC /
  gold #E8B944), fonts, card/pill/section helpers. No gradients or glow.
- Left sidebar and page area, min window 1366x768:
  - DEVICE: Overview, Connection (ADB, WiFi, LocalSend, WPD)
  - LIBRARY: Sync & Pipeline, Curation Stages, Duplicates, Favorites & Playlists, Completeness
  - DOWNLOADS: Spotify Link, Batch Rebuild, Album Promotion
  - TOOLS: Genre, Reports & Logs, Cache & Maintenance, Settings & Toggles
- Bottom dock, in Studio's player-bar position: current job, sync/audit stats, Cancel,
  expandable live log. Visible on every page so a long run is never hidden.
- Overview: device name, storage cards from existing free-space code, stat pills, quick
  workflows. Device work only happens on click (avoids contending with other sessions).
- Popups/viewers get the palette only.

## Phase 3 -- Format picker
- Spotify Link page: inline URL box, format dropdown, if-unavailable choice, Preview, Download.
- Formats: Best available (today's behaviour, default) / Hi-Res FLAC 24-bit / FLAC CD /
  MP3 320 / AAC-M4A.
- `walkman_link_sync.py --format X --on-miss keep|skip`; sets a config target read by the
  waterfall and both post-download sites (downloader.py:3519, :3920). Verify the album
  streamrip path (:3397) honours it too.
- Rules:
  - Check the real file with mutagen after download (codec, bit depth, rate), never the extension.
  - Down-convert only (FLAC -> MP3/AAC). Never lossy -> FLAC: that fakes quality.
  - Chosen format is exempt from the low-storage MP3 downgrade.
  - Result lists requested vs delivered per track.
  - A track already on the device is skipped and reported with its current format;
    no replacing in this version (it would be a delete).

## Phase 4 -- Verify
- Launch real GUI, screenshot every page, click through non-destructive buttons.
- Button snapshot test, new format tests, full suite vs baseline.
- Live Link Sync dry-run; device write only with user go-ahead.

## Phase 5 -- Library browser (added at sign-off)
- Sidebar LIBRARY gains All Songs, Albums, Artists, Hi-Res Audio with count pills.
- Reads a cached index built by an explicit "Scan library" click (read-only device scan);
  browsing never touches the device. Bit depth and sample rate need a header read per file,
  so reuse existing scan/inventory data first and check how long a full scan takes.

## Decisions
- If a track isn't available in the chosen format: default keep best available, with
  requested vs delivered shown; per-download switch to skip.
- Hi-res source: Qobuz through streamrip. Login attempt 2026-11-01 rejected as invalid
  credentials; picker is built regardless and reports honestly until a source works.

## Out of scope unless approved
Audio player, lyrics, trim, SenseMe, backup.

## Phase 6 -- Port of left-out features (2026-11-01, user request)
Player (ffplay), lyrics (lyrics_fetch), trim (ffmpeg, new file only), backup/restore (walkman_backup.py, restore adds missing
files only), Refresh library (walkman_tree_gen.py), Qobuz login panel with token support.
Not ported: SenseMe (upstream lists it for classic Sony OS and its local player, not Android Walkmans; it would rewrite tags
for no device effect, and needs librosa); backup encryption.
