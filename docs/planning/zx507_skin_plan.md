# NW-ZX507 Walkman Skin Plan — route comparison

**Goal:** change the look of music playback on the ZX507 (ideally the stock player, cassette UI
included) **without bricking the device**. Rooting is now shelved (brick risk > cosmetic payoff)
and lives in Appendix A as a last resort only.

**Key fact for every route below:** the stock player package is
**`com.sony.walkman.highresmediaplayer`** (v1.2.3, confirmed by dumping the on-device APK) — *not*
`com.sony.walkman.music`. Its theme is driven by ~20 color resources (A1, B0/B1, C1–C7, P1/P2,
White0–3) plus ~53 white glyph PNGs; the Hi-Fi Silver palette + brushed-silver glyphs for these
are already built in `android/hifi_silver_overlay/build.py`.

---

## Route comparison (best first)

| # | Route | Keeps Sony hi-res/DSP audio? | Keeps real cassette UI? | Custom art/colours? | Risk | Verdict |
|---|-------|:---:|:---:|:---:|:---:|---------|
| 1 | **Companion app (MediaSession control)** | ✅ yes | ❌ own screen instead | ✅ full | none | **Recommended** |
| 2 | Clone + reskin + re-sign the APK | ❌ **almost certainly lost** | ✅ yes | ✅ full | low (brick: none) | Only if you don't care about DAC path |
| 3 | Global colour grading via ADB | ✅ yes | ✅ yes | ⚠️ colour only, device-wide | none | Nice zero-effort add-on |
| 4 | Rootless RRO / Substratum (Andromeda) | ✅ yes | ✅ yes | ✅ | none | **Blocked — see §4, don't pursue** |
| A | Root + system overlay | ✅ yes | ✅ yes | ✅ full | **brick** | Appendix A, last resort |

---

## 1. Companion app controlling the stock player — RECOMMENDED

A normal user app (`adb install`, no root, no risk) that drives
`com.sony.walkman.highresmediaplayer` through its MediaSession:
- `NotificationListenerService` + `MediaController` → title, artist, album, cover art,
  position/duration, and transport (play/pause, next/prev, seek, shuffle, repeat).
  Volume via `AudioManager`.
- **Sony keeps doing playback** → hi-res output, DSEE Ultimate, Vinyl Processor, Direct Source,
  EQ and your playlists/favorites are 100% intact.
- Renders the Hi-Fi Silver look; reuses the palette + glyphs already in `build.py`.
- **The one trade-off:** you open this app instead of Sony's player screen, so you **lose the live
  cassette-reel animation** (we can draw our own cassette/VU visualizer, but it won't be Sony's).
- First build slice: the now-playing screen (art + transport + seek), then volume + shuffle/repeat.

## 2. Clone + reskin + re-sign the stock APK

Keeps Sony's *actual* cassette UI and your custom art, runs beside the original under a new package
name — but with a decisive audio catch.
- **Steps (plan only):** `adb` pull `com.sony.walkman.highresmediaplayer` → unpack with Apktool →
  replace cassette JPGs (`ic_audio_play_cassette_*`, `ic_audio_play_tape_reel_*_NN`) + the colour
  resources → rename package in the manifest (e.g. `...highresmediaplayer.mod`) → rebuild → sign
  with your own key → `adb install`.
- **Why it's brick-safe:** pure user-space app install; no system partition, no bootloader.
- **The catch (HIGHLY LIKELY, must verify before investing effort):** Sony's dedicated DAC / hi-res
  path is gated to the **original signed, system-privileged package**. The clone loses the
  system signature and privileged perms (`WRITE_MEDIA_STORAGE`, `DEVICE_POWER`) and talks to the
  stock-only `IzmAudioManager` as an ordinary app → Android routes it through the **standard
  system mixer**, not Sony's DAC path. You'd get the cassette skin but **phone-grade audio** on an
  audiophile device. For a Walkman this is usually a dealbreaker.
- **Verify cheaply before committing:** build the clone, play a 24/96 FLAC, check whether the
  device still shows its hi-res indicator / whether DSEE+Direct Source still engage. If they don't,
  abandon this route.

## 3. Global colour grading via ADB (zero-risk add-on)

Doesn't reskin anything, but recolours the whole UI — including the untouched cassette screen —
with **zero audio loss and full reversibility**, no root:
- Grayscale: `settings put secure accessibility_display_daltonizer_enabled 1` +
  `settings put secure accessibility_display_daltonizer 0`
- Off: set `..._enabled 0`.
- Trade-off: device-wide colour grading only; cannot swap cassette artwork or do a partial palette.
- Good as a "Y2K/monochrome" quick win layered under whichever real route we pick.

## 4. Rootless RRO / Substratum — BLOCKED (evidence, don't pursue)

The paste suggests Andromeda-style rootless overlays. We have **direct evidence this is dead** on
this device:
- The ZX507 **does** run OverlayManager (`cmd overlay list` shows an enabled systemui dark overlay),
  so OMS presence isn't the issue.
- Our Hi-Fi Silver RRO failed at **install time**, before any enable:
  `INSTALL_FAILED_INTERNAL_ERROR … Overlay … must be signed with the platform certificate.`
- Andromeda grants the *enable* permission over ADB; it cannot bypass the **install-time platform-
  signature check** on overlay packages. Re-signing with our own key doesn't satisfy it (only
  Sony's key does). → No rootless overlay path exists here. Closed.

---

## Recommended path forward
1. **Build Route 1 (companion app)** — the only route that keeps Sony's audio *and* gives a full
   custom skin, at zero risk. Accept losing the live cassette animation (or rebuild our own).
   → **Detailed build plan + album-reactive cassette renderer: `zx507_companion_app_plan.md`.**
2. **Layer Route 3** if you also want a global monochrome/retro grade over everything.
3. Only try **Route 2** if keeping Sony's literal cassette screen matters more than DAC-quality
   audio — and verify the audio downgrade first with the 24/96 test before building it out.
4. **Route 4 is closed.** **Appendix A (root) stays shelved** unless you later decide the risk is
   acceptable for reasons beyond this skin.

---

## Appendix A — Root (SHELVED, last resort, brick risk)

Only revisit if you accept possible **hard brick (no confirmed public rescue for this SoC)**,
a **factory-reset wipe** on unlock, and voided warranty. If ever pursued, the gating rule stands:
**resolve all of these from primary sources before any irreversible step** —
exact firmware build → matching stock boot image; verified ZX507 unlock command; partition/A-B slot
layout; and a **confirmed soft-brick recovery path**. Then: back up internal storage (unlock wipes
it) → unlock → Magisk-patch the stock boot → flash → verify → install the Hi-Fi Silver overlay as a
**trusted system overlay via a Magisk module** (`/product/overlay`), which is the only way the
already-built RRO gets accepted. Keep the pristine stock boot image on hand throughout as the
restore anchor. Sources to verify against: Head-Fi NW-ZX500 thread
(https://www.head-fi.org/threads/sony-nw-zx500.914486/); notcbw's Android-Walkman work (2019 repo
appears moved/renamed — locate current home, try the Wayback Machine).
