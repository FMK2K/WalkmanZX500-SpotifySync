"""Build the "Hi-Fi Silver" runtime resource overlay (RRO) for Sony's
HighResMediaPlayerApp (com.sony.walkman.highresmediaplayer) on the ZX507.

Look inspired by AKhod's AIMP "Hi-Fi Silver v3.0" (aimp.ru catalog 1220) —
no AIMP assets are used. Sony's own white glyphs are re-tinted to brushed
silver; the theme palette (colors A1..White3) is swapped for gunmetal +
blue-display accents. Sony's APK is never modified.

    python android/hifi_silver_overlay/build.py   ->  build/hifi_silver_overlay.apk

Install (unrooted Android 9 may refuse a non-platform-signed overlay — test):
    adb install -r build/hifi_silver_overlay.apk
    adb shell cmd overlay enable com.feisalk.overlay.hifisilver
    adb shell am force-stop com.sony.walkman.highresmediaplayer
Revert:  adb shell cmd overlay disable com.feisalk.overlay.hifisilver
"""
import io
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SONY_APK = ROOT / "archive/hires_decompile/walkman_HiRes(95)/HighResMediaPlayerApp.apk"
SDK = Path(r"C:\Program Files (x86)\Android\android-sdk")
BT = SDK / "build-tools/35.0.0"
ANDROID_JAR = SDK / "platforms/android-34/android.jar"
JDK = Path(r"C:\Program Files\Java\jdk-19\bin")
OUT = HERE / "build"
PKG = "com.feisalk.overlay.hifisilver"
TARGET = "com.sony.walkman.highresmediaplayer"

ACCENT = "#FF4FB0F0"  # blue hi-fi display
PALETTE = {
    "A1": ACCENT, "C4": ACCENT, "R2": ACCENT,       # was Sony gold #c0a565
    "B0": "#FF1B1E21",                              # window bg -> gunmetal
    "B1": "#FF2B2F34",                              # floating / dialogs
    "P1": "#FF24282C", "P2": "#FF141618",           # primary / status bar
    "C1": "#FFE4E7EA", "C2": "#99E4E7EA", "C3": "#61E4E7EA",  # silver text
    "White0": "#FFCDD2D7",                          # progress / foreground
    "R1": "#334FB0F0",                              # ripple
}

# Sony's white glyph PNGs to brush silver; gold ones go to the accent.
SILVER = ("btn_audio_", "btn_music_library_filter_", "btn_se_setting_",
          "ic_dropdown_", "ic_se_setting_equalizer_", "indicator_")
GOLD = ("btn_music_library_filter_hi_res_normal", "ic_audio_play_hr_mark")


def brushed(im: Image.Image) -> Image.Image:
    """Keep the glyph's alpha, fill it with a top-light/bottom-dark aluminium ramp."""
    w, h = im.size
    ramp = Image.new("RGBA", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        v = round(0xF4 - t * (0xF4 - 0x9A))
        ramp.putpixel((0, y), (v, v + 2, v + 5, 255))
    out = ramp.resize((w, h))
    out.putalpha(im.getchannel("A"))
    return out


def tint(im: Image.Image, hex_rgb: str) -> Image.Image:
    out = Image.new("RGBA", im.size, "#" + hex_rgb[-6:])
    out.putalpha(im.getchannel("A"))
    return out


def run(*cmd):
    print(">", Path(cmd[0]).name, *cmd[1:3], "...")
    subprocess.run([str(c) for c in cmd], check=True)


def main():
    shutil.rmtree(OUT / "res", ignore_errors=True)
    res = OUT / "res"
    (res / "values").mkdir(parents=True)
    (res / "values/colors.xml").write_text(
        "<resources>\n" + "".join(f'  <color name="{k}">{v}</color>\n' for k, v in PALETTE.items())
        + "</resources>\n", encoding="utf-8")

    n = 0
    with zipfile.ZipFile(SONY_APK) as z:
        for name in z.namelist():
            stem = name.rsplit("/", 1)[-1][:-4]
            if not (name.startswith("res/drawable") and name.endswith(".png")) or stem.endswith(".9"):
                continue
            if stem.startswith(GOLD):
                fx = lambda im: tint(im, ACCENT)
            elif stem.startswith(SILVER):
                fx = brushed
            else:
                continue
            dst = OUT / name  # mirror Sony's density dir so every config is overridden
            dst.parent.mkdir(parents=True, exist_ok=True)
            fx(Image.open(io.BytesIO(z.read(name))).convert("RGBA")).save(dst)
            n += 1
    print(f"{n} glyphs re-tinted, {len(PALETTE)} colors overridden")

    (OUT / "AndroidManifest.xml").write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{PKG}">
  <overlay android:targetPackage="{TARGET}" android:priority="1"/>
  <application android:hasCode="false" android:label="Hi-Fi Silver"/>
</manifest>
""", encoding="utf-8")

    unsigned, aligned, apk = OUT / "unsigned.apk", OUT / "aligned.apk", OUT / "hifi_silver_overlay.apk"
    ks = OUT / "overlay.keystore"
    run(BT / "aapt2.exe", "compile", "--dir", res, "-o", OUT / "compiled.zip")
    run(BT / "aapt2.exe", "link", "-o", unsigned, "-I", ANDROID_JAR, "--manifest", OUT / "AndroidManifest.xml",
        "--min-sdk-version", "28", "--target-sdk-version", "28", "--no-resource-removal", OUT / "compiled.zip")
    run(BT / "zipalign.exe", "-f", "4", unsigned, aligned)
    if not ks.exists():
        run(JDK / "keytool.exe", "-genkeypair", "-keystore", ks, "-storepass", "android", "-keypass", "android",
            "-alias", "overlay", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=HiFiSilver")
    run(JDK / "java.exe", "-jar", BT / "lib/apksigner.jar", "sign", "--ks", ks, "--ks-pass", "pass:android",
        "--out", apk, aligned)
    print("built", apk)


if __name__ == "__main__":
    sys.exit(main())
