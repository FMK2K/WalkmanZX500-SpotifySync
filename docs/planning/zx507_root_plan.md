# NW-ZX507 Rooting Plan — to unlock custom skinning of the stock player

**Status:** PLAN ONLY. Nothing has been executed on the device. No step below is run until
Phase 1's open questions are all answered from primary sources.
**Goal that justifies the risk:** get write access to a system partition so the Hi-Fi Silver
resource overlay (`android/hifi_silver_overlay/`) — rejected on the unrooted device because it
isn't platform-signed — can be installed as a trusted system overlay. Rooting is the *only*
remaining path to skin the official `com.sony.walkman.highresmediaplayer` app.

---

## 0. Hard truths — read before deciding to start

| Risk | Reality on the ZX500 series |
|------|-----------------------------|
| **Bricking** | A boot image that doesn't match your *exact* firmware build can leave the device unbootable. Unlike a phone, there is **no guaranteed public emergency-download rescue** for this SoC. Assume a hard brick may be unrecoverable. |
| **Data wipe** | Unlocking the bootloader **factory-resets the device** (wipes internal storage + settings). Everything curated onto internal storage must be backed up first. |
| **Audio / DRM** | These Walkmans hold device-specific keys. Rooting/relocking has in the past been linked to loss of certain functionality for some users. **Unverified for current firmware — must confirm in Phase 1.** |
| **Warranty** | Unlocking the bootloader voids it and is logged on the device. |
| **Reversibility** | Re-locking is possible but is itself a flashing step with its own brick risk. |

**Decision gate:** The payoff is cosmetic (a skin). If any of the above is unacceptable, stop here
and use the no-root companion-app route instead (`android/hifi_silver_overlay/build.py` palette
reused in a MediaSession-controlled app). Rooting is only worth it if you also want the *other*
things root enables (volume-cap removal, systemless mods, etc.).

---

## 1. Phase 1 — Information gathering & verification (READ-ONLY, no risk)

No device writes in this phase. Resolve **every** open question before Phase 2.

1. **Read exact firmware/build** (read-only adb):
   - `adb shell getprop ro.build.fingerprint`
   - `adb shell getprop ro.build.version.incremental`
   - `adb shell getprop ro.product.model` (expect `NW-ZX507`)
   - `adb shell getprop ro.boot.slot_suffix` (does it have A/B slots? changes which partition to flash)
2. **Confirm the current, working rooting method for THIS model + firmware** from primary sources:
   - notcbw's Android-Walkman work (repo appears moved/renamed since 2019 — locate the current home).
   - Head-Fi "Sony NW-ZX500" mega-thread (the pages around the rooting posts).
   - XDA, if a ZX500 thread exists.
3. **Confirm partition + unlock specifics** (do NOT assume phone defaults):
   - Does it use `fastboot flashing unlock` or a vendor-specific unlock?
   - Which partition holds the kernel: `boot`, `init_boot`, or an A/B-slotted `boot_a`/`boot_b`?
   - Does `adb reboot bootloader` reach a real fastboot, or is a key combo / test point needed?
4. **Confirm a recovery path EXISTS for your firmware before touching anything:**
   - Where does the matching **stock boot image** come from? (firmware dump / community mirror)
   - Is there a Sony firmware restore (updater package applied on-device) that recovers a soft-brick?
   - Document the exact unbrick steps *before* you need them (Phase 8).

### Open questions that MUST be answered (gating):
- [ ] Exact firmware build string of this unit → which stock boot image matches it?
- [ ] Verified unlock command for ZX507 (not a generic phone guide)?
- [ ] Partition name + A/B slot layout?
- [ ] Confirmed soft-brick recovery procedure for this firmware?
- [ ] Any current-firmware reports of audio/DRM loss after root?

---

## 2. Phase 2 — Acquire & stage toolchain (no device writes)

- Android platform-tools (adb + fastboot) — already present on this PC.
- **Matching stock firmware / boot image** for the exact build from Phase 1. Verify checksum.
- **Magisk** APK (current stable) to patch the boot image.
- Keep the **original unpatched boot image** untouched as the restore anchor.
- Stage everything in its own folder; never overwrite the pristine stock image.

---

## 3. Phase 3 — Full backup (do before any irreversible step)

- Pull everything off internal storage (music, playlists, favorites DB) — unlock **wipes** it.
  Tie-in: the existing sync tooling + `walkman_favplaylist_apply.py` can re-push afterward, but
  the device's favorite stars survive only for files that still exist post-wipe, so **export the
  favorites/playlist state now**.
- Record: current firmware version, `getprop` dump, Magisk-less boot image copy.
- Note the re-star plan (`restar_merged.json`) is already pending from prior sessions — fold the
  post-root re-star into that.

---

## 4. Phase 4 — Unlock bootloader (FIRST irreversible step → triggers wipe)

> Exact commands come from Phase 1 verification. Sketch only:
1. Enable Developer options → OEM unlocking + USB debugging.
2. `adb reboot bootloader`
3. `fastboot devices` (confirm it's seen)
4. `fastboot flashing unlock` **(or the ZX507-specific command confirmed in Phase 1)** → confirm on-device.
5. Device wipes + reboots. Re-enable USB debugging.

**Checkpoint:** if the device does not come back up here, go to Phase 8 before doing anything else.

---

## 5. Phase 5 — Patch boot image with Magisk (on-device, reversible)

1. `adb push <stock_boot>.img /sdcard/`
2. Install Magisk APK, open it → Install → "Select and Patch a File" → the stock boot image.
3. `adb pull /sdcard/Download/magisk_patched-*.img` back to the PC.
- Nothing flashed yet; fully reversible to here.

---

## 6. Phase 6 — Flash patched boot (second irreversible step)

1. `adb reboot bootloader`
2. `fastboot flash <boot|init_boot|boot_a/_b — per Phase 1> magisk_patched-*.img`
3. `fastboot reboot`
- If it boot-loops → re-flash the **pristine stock** image to the same partition (Phase 8), which
  returns you to unrooted-but-working.

---

## 7. Phase 7 — Verify root, then install the skin (the actual goal)

1. Confirm Magisk shows "installed" and a root check passes.
2. Install the Hi-Fi Silver overlay. With root, the platform-signature block is bypassable by
   making it a **system/trusted overlay** rather than a user app. Two candidate methods (pick in
   a follow-up once rooted — do not pre-build blind):
   - **Magisk module** that drops the overlay APK into a system overlay dir (`/product/overlay`
     or `/vendor/overlay`), where overlays are trusted without the platform cert. Systemless =
     easy to remove, survives OTA-less setup.
   - Or a Magisk module that directly overlays the few hard-coded-background layouts the RRO
     can't reach (library top, play queue, mini-player, playlist picker — noted in build.py),
     giving a more complete skin than the overlay alone.
3. Re-run the sync + re-star (`restar_merged.json`) to restore favorites/playlists post-wipe.

---

## 8. Phase 8 — Recovery / unbrick (keep open during Phases 4–6)

- **Soft brick (boot-loop, still reaches fastboot):**
  `fastboot flash <partition> <pristine_stock_boot>.img` → `fastboot reboot`. Returns to stock unrooted.
- **No fastboot / black screen:** this is the dangerous case with no confirmed public rescue —
  **this is why Phase 1 must confirm a recovery path before Phase 4.** Do not start Phase 4 without it.
- Keep the pristine stock boot image and the stock firmware package within reach the whole time.

---

## Rollback to stock (if you later regret it)
1. Flash pristine stock boot to the kernel partition (removes root).
2. Optionally `fastboot flashing lock` (re-lock — itself a flashing step, own brick risk; may re-wipe).

---

## Sources to verify against in Phase 1 (do not trust generic phone guides)
- Head-Fi — Sony NW-ZX500 thread (rooting posts): https://www.head-fi.org/threads/sony-nw-zx500.914486/
- notcbw's Android-Walkman work (locate current repo home — 2019 originals appear moved/renamed).
- XDA generic Magisk+fastboot references (method shape only, NOT device specifics):
  https://xdaforums.com/t/root-almost-every-device-with-magisk-fastboot.4024703/
