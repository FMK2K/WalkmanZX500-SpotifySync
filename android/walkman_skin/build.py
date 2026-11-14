"""Gradle-free build for the Walkman Skin app (M1 Sony-session probe).

Only framework APIs are used (no AndroidX), so we package straight with the
Android SDK tools already on this machine — aapt2 + javac + d8 + apksigner —
no Gradle, no network. Mirrors android/hifi_silver_overlay/build.py.

    python android/walkman_skin/build.py   ->  build/walkman_skin.apk

Install + grant + read the answer (zero-risk, reversible):
    adb install -r android/walkman_skin/build/walkman_skin.apk
    adb shell cmd notification allow_listener com.feisalk.walkmanskin/.SonyListener
    adb shell am start -n com.feisalk.walkmanskin/.MainActivity
    adb logcat -d -s WALKMANSKIN
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE / "app"
SRC = APP / "src/main"
SDK = Path(r"C:\Program Files (x86)\Android\android-sdk")
BT = SDK / "build-tools/35.0.0"
ANDROID_JAR = SDK / "platforms/android-34/android.jar"
JDK = Path(r"C:\Program Files\Java\jdk-19\bin")
OUT = HERE / "build"
PKG = "com.feisalk.walkmanskin"


def run(*cmd):
    print(">", Path(str(cmd[0])).name, *[str(c) for c in cmd[1:4]], "...")
    subprocess.run([str(c) for c in cmd], check=True)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    classes = OUT / "classes"
    classes.mkdir(parents=True)

    # 1) link resources + manifest into a base APK (no res dir — manifest only)
    base = OUT / "base.apk"
    run(BT / "aapt2.exe", "link", "-o", base, "-I", ANDROID_JAR,
        "--manifest", SRC / "AndroidManifest.xml",
        "--min-sdk-version", "28", "--target-sdk-version", "28")

    # 2) compile Java against android.jar -> Java 8 bytecode (d8-safe)
    javas = [str(p) for p in (SRC / "java").rglob("*.java")]
    run(JDK / "javac.exe", "-source", "8", "-target", "8",
        "-bootclasspath", ANDROID_JAR, "-d", classes, *javas)

    # 3) dex
    dex_classes = [str(p) for p in classes.rglob("*.class")]
    run(JDK / "java.exe", "-cp", BT / "lib/d8.jar", "com.android.tools.r8.D8",
        "--min-api", "28", "--output", OUT, *dex_classes)

    # 4) add classes.dex into the base apk
    import zipfile
    unsigned = OUT / "unsigned.apk"
    shutil.copy(base, unsigned)
    with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as z:
        z.write(OUT / "classes.dex", "classes.dex")

    # 5) align + sign (stable keystore kept OUTSIDE the wiped build dir, so app
    #    updates keep the same signature; created once)
    aligned, apk = OUT / "aligned.apk", OUT / "walkman_skin.apk"
    ks = HERE / "debug.keystore"
    run(BT / "zipalign.exe", "-f", "4", unsigned, aligned)
    if not ks.exists():
        run(JDK / "keytool.exe", "-genkeypair", "-keystore", ks, "-storepass", "android",
            "-keypass", "android", "-alias", "d", "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000", "-dname", "CN=WalkmanSkin")
    run(JDK / "java.exe", "-jar", BT / "lib/apksigner.jar", "sign",
        "--ks", ks, "--ks-pass", "pass:android", "--out", apk, aligned)
    print("built", apk)


if __name__ == "__main__":
    sys.exit(main())
