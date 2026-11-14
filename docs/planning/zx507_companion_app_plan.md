# ZX507 "Hi-Fi Silver" Companion App — Route 1 build plan

Chosen route from `zx507_skin_plan.md` §1: a no-root Kotlin app that controls the stock player
(`com.sony.walkman.highresmediaplayer`) through its MediaSession, so **Sony keeps doing playback**
(hi-res / DSEE / Direct Source / EQ all intact) while we render our own skin — centred on a crisp,
album-reactive **procedural cassette animation**.

**Audience:** the build (you + future sessions). **Status:** PLAN ONLY, no code yet.
**Non-negotiable first step:** Phase 0 proves the session actually exposes what we need before any
app is written.

---

## Phase 0 — Feasibility proof (READ-ONLY on device, gating)

Everything downstream assumes Sony publishes a usable MediaSession. Confirm it first, while a
track is playing on the stock player:

- `adb shell dumpsys media_session` → find the `com.sony.walkman.highresmediaplayer` session and record:
  - [ ] **Metadata keys present** — title, artist, album, `METADATA_KEY_DURATION`, and crucially
        `METADATA_KEY_ALBUM_ART` (a real Bitmap) vs only an ART_URI. (If art is URI/absent we read
        hi-res art from MediaStore / the on-device file instead — we already know the library.)
  - [ ] **Supported actions bitmask** — PLAY, PAUSE, SKIP_NEXT, SKIP_PREV, SEEK_TO. (Seek may be
        absent; if so, scrubber becomes display-only.)
  - [ ] **PlaybackState** updates position + `speed` as expected.
- `adb shell dumpsys media_session | grep -i volume` / confirm `STREAM_MUSIC` responds to
  `AudioManager`. The Walkman's hardware buttons already target the active session.

**Gate:** if title/art/duration + play/pause/skip are present → GO. If the session is private or
metadata-less → this route degrades to display-only and we reconsider. (Standard Android music
apps almost always expose this; verify, don't assume.)

### Phase 0 RESULTS (2026-11-14, both players active on device)

| | Sony `highresmediaplayer` | **AIMP** `com.aimp.player` |
|---|---|---|
| actions | `126` = play/pause/next/prev/ff/rew | `2375167` = above **+ SEEK_TO** + custom (favs, repeat, group) |
| **position** | **0 — not reported** while state=playing | **live** (e.g. 75867 ms) |
| metadata | size 8 (title/artist/album) | size 15, **queue of 12,154**, ratings (hearts) |
| state seen | 3 (playing) | 2 (paused) |

**Verdict:** GO, but the control target decides the design:
- **AIMP is the far better target** — live position + SEEK_TO are exactly what the cassette
  winding + scrubbing need. Sony's session gives **no seek and position=0**, so against Sony the
  cassette can only spin (no wind-across, no scrub) and the seek bar is display-only.
- User is **already running AIMP** with their full library loaded → the "keep Sony's DSP" concern
  is likely moot. Trade-off if targeting AIMP: no Sony *software* DSP (DSEE/Vinyl/Direct Source);
  hardware S-Master amp is still in the OS path.
- **AIMP also natively supports skins** (`.aimpskin`, the format of the original Hi-Fi Silver ref
  aimp.ru#1220) — but album-reactive procedural translucency is beyond that format, so the
  companion app is still the path for *our* cassette; it would just control AIMP.

**Residual Phase 0 item:** confirm album-art delivery (Bitmap vs URI) + `METADATA_KEY_DURATION`
for the chosen target by reading the live `MediaMetadata` from M1 (dumpsys truncates to description).

### DECISION — control target = **SONY** (locked 2026-11-14, user choice)
Keeps Sony's software DSP (DSEE/Vinyl/Direct Source).

**M1 LIVE-CONTROLLER FINDINGS (2026-11-14, corrects the dumpsys reading):** read via a real
`MediaController`, the Sony session is much richer than dumpsys implied —
- ✅ **Live position** — advances correctly (pos 55524 → 65101 over ~9.5 s at 1.0×). The dumpsys
  `position=0` was a snapshot artefact; **real position IS available**, so the cassette winds
  accurately with **no self-clock needed**.
- ✅ **`METADATA_KEY_DURATION` present** (e.g. 240822 ms).
- ✅ **Album art is delivered** as a **500×500 Bitmap under `METADATA_KEY_ART`** (note: *not*
  `METADATA_KEY_ALBUM_ART`, which is null — read ART, fall back to ALBUM_ART). Hi-res art can still
  come from the on-device file if 500² isn't enough.
- ❌ **No SEEK_TO** (`actions=126`, `seek=false`) → **no scrubbing**; the tape/seek bar is
  **display-only**. Works: play / pause / next / prev / fast-fwd / rewind.

**Cassette position = real `PlaybackState.getPosition()`** interpolated between callbacks
(last position + speed × elapsed). Self-clocking is dropped (keep only as a fallback if a given
track ever reports no duration).

---

## Phase 1 — App skeleton & session bridge

- **Stack:** Kotlin + Jetpack Compose, single Activity, `minSdk 28` / `target 28`, Material3 theme
  seeded with the Hi-Fi Silver palette already in `android/hifi_silver_overlay/build.py`
  (reuse the same hex values so overlay + app match).
- **Permission:** `BIND_NOTIFICATION_LISTENER_SERVICE` — a `NotificationListenerService` is the
  supported way to reach `MediaSessionManager.getActiveSessions(...)` without system privilege.
  User grants once in Settings → Notification access; app shows a first-run prompt + deep link.
- **Bridge:** resolve the Sony `MediaController`, register `MediaController.Callback`:
  - `onMetadataChanged` → title / artist / album / art bitmap / duration.
  - `onPlaybackStateChanged` → state / position / speed.
  - Position is **interpolated** (last state position + speed × elapsed), not polled, with a
    ~250 ms UI tick; re-sync on every state change.
- **Transport:** `controller.transportControls` for play/pause/next/prev/seekTo.
  Volume via `AudioManager.setStreamVolume(STREAM_MUSIC, …)`.

---

## Phase 2 — The cassette renderer (the centrepiece)

Reference look: the translucent tinted-shell grid (shells where reels/hubs/screws/tape show
through the plastic) + a crisp, premium photoreal feel with an optional scratch/grain overlay.
**Everything is drawn procedurally (vector) on a Compose `Canvas`** — no Sony sprite JPGs — so it's
razor-sharp at the device's native resolution and reacts to *real* playback position, not a 57-
frame loop.

### 2a. Colour + translucency from the album cover
- Extract with **androidx.palette** `Palette` from the current art bitmap:
  `vibrant → dominant → muted` fallback chain = **shell tint**; a darker swatch = internal cavity;
  `lightVibrant`/`titleTextColor` = label + text contrast.
- **Translucency is randomised per album (stable), per the grid refs:**
  - Shell fill = tint composited over a darker "mechanism" layer so the reels/tape read through it
    (the tinted-transparent cassettes in the grid).
  - **How transparent is random per album, not a saturation formula** — but **seeded from the album
    identity** (`Random(hash(albumId ?: "artist|album")).nextFloat()`) so a given album *always*
    gets the same shell and doesn't reshuffle on every reopen; across albums it varies freely.
  - Map that seeded 0..1 roll onto a sensible band, `alpha ≈ 0.62–0.88`, so every shell still reads
    as tinted plastic (never fully opaque, never invisible) while spanning the grid's clear→frosted
    range. Keep one clamp constant to tune the band later.
  - Optional flavours mirroring the grid — **glitter** (sparse specular speckle) and **foil**
    (metallic gradient) — also rolled from the same per-album seed, off by default.
- **Crossfade** shell colour over ~400 ms on track change so it feels like the tape colour "is" the
  album. Cache palette per album to avoid recompute.

### 2b. Geometry (all proportional, resolution-independent)
- Compact-cassette proportions (~100 × 64 unit shell, rounded corners), scaled to fit width.
- Two reels (supply L, take-up R) centred on hub axes; hub teeth (sprocket) drawn inside the hub
  window; two circular hub windows; central label area; screw dots; the lower "tape path" slot.
- **Tape pack radius** on each reel from progress: `rL = f(1 - p)`, `rR = f(p)` where
  `p = position/duration` from the live `PlaybackState` + `METADATA_KEY_DURATION` (both confirmed
  available on Sony in M1), so the tape visibly winds left→right across the track. Min/max radii
  clamp to hub and shell. Fall back to spin-only only if a track ever reports no duration.

### 2c. Animation
- Reels spin **only while playing**; `Animatable` angular position driven by Choreographer/
  Compose frame clock. **Constant linear tape speed** → angular velocity ∝ `1/packRadius`, so the
  nearly-empty reel spins faster (physically correct, looks right).
- Pause = ease spin to rest (~300 ms), not a hard stop. Seek = jump pack radii + a short catch-up.
- Subtle life: faint tape sheen, a moving specular highlight across the glossy shell, gentle
  parallax of the highlight on device tilt (optional, `SensorManager`, cheap).

### 2d. Crispness / premium finish (flyerwrk cue)
- Vector strokes + radial/linear gradients for shell depth (edge darkening, top highlight).
- **Optional grain/scratch overlay** at low opacity, toggleable (retro vs clean), as the top layer.
- Target 60 fps; keep the per-frame path allocation-free (prebuild Paths, mutate transforms only).

---

## Phase 3 — Screen layout & controls

- **Now-playing:** cassette fills the upper two-thirds; title/artist/album below on the J-card label;
  HR badge when the track is hi-res (reuse `ic_audio_play_hr_mark` → accent).
- **Transport row:** prev / play-pause / next (+ optional ff/rew) in brushed-silver glyphs (reuse
  the app's own palette; no Sony assets needed). **Seek bar is display-only** — Sony exposes no
  SEEK_TO, so the tape path shows progress but is not scrubbable (don't wire a scrub gesture).
- **Volume:** vertical edge slider or rely on hardware buttons.
- **Shuffle/repeat** reflect + toggle session state (if the action is supported — Phase 0).
- Degrade gracefully when an action/metadata is missing (hide the control, don't crash).

---

## Phase 4 — Build, install, iterate

- Gradle wrapper + AGP + Kotlin + Compose; builds against installed SDK (platforms 34/35,
  build-tools 35, JDK 19 present). Sign with a local debug/release key (gitignored, like the
  overlay keystore).
- `adb install -r` — plain user app, **zero brick risk, fully reversible** (`adb uninstall`).
- Live-iterate colour/geometry constants against real albums on device.

---

## Milestones (incremental, each independently testable)
1. **M0 Phase 0 dumpsys proof** → GO/NO-GO. *(no code)*
2. **M1** ✅ DONE — framework-only probe app; confirmed Sony gives live position/duration/art.
3. **M2** ✅ DONE — static album-tinted translucent cassette, live Sony data, verified on-device.
   (Own colour extractor instead of AndroidX Palette → stays on the Gradle-free build. Cover shows
   through the centre window; shell tint from cover + per-album seeded translucency.)
   Refinement backlog for M3: album-art could also be a faint full-shell backdrop; retune reel size.
4. **M3** reels spin; pack radii wind across via self-clocked position + duration (metadata/library);
   play/pause/next/prev wired. (No seek — Sony constraint.)
5. **M4** transport + volume + HR badge; graceful degradation (spin-only if duration unknown).
6. **M5** polish: crossfades, sheen, optional grain/glitter/foil, tilt parallax.

---

## Known trade-offs & open questions
- **Loses Sony's live cassette screen** — accepted; we render our own (crisper, album-reactive).
- **Separate app icon**, not the stock player UI — you open this to get the skin.
- **Album-art resolution** from the session may be low → fall back to on-device hi-res file art
  (we already map the library). Confirm in Phase 0.
- **Seek/shuffle support** depends on Sony's exposed actions — Phase 0 decides.
- **Spectrum/VU visualizer** would need `RECORD_AUDIO` + `Visualizer` on session 0 and may read
  zero against Sony's path — **out of scope for v1**, revisit later.

## Reuse from existing work
- Palette + 53 brushed-silver glyph pipeline: `android/hifi_silver_overlay/build.py`.
- Playlists/favorites already managed on the Sony side (`walkman_favplaylist_apply.py`,
  `restar_merged.json`) — unaffected; the app only *controls* playback, it doesn't own the library.
