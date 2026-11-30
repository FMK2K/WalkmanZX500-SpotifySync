"""Play, trim and fetch device tracks on the PC, using ffplay/ffmpeg from PATH.

Nothing here writes to the device. Trim output is a new file; the source is untouched.
"""
import hashlib
import pathlib
import shutil
import subprocess

import config

CACHE = config.STATE_DIR / "media_cache"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_player = None


def pull(run_adb, device_path: str) -> pathlib.Path:
    """Copy one track to the PC. ponytail: cache holds one track, keep more if replays get slow."""
    name = hashlib.sha1(device_path.encode()).hexdigest()[:12] + pathlib.PurePosixPath(device_path).suffix
    out = CACHE / name
    if out.exists():
        return out
    shutil.rmtree(CACHE, ignore_errors=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    rc, _, err = run_adb("pull", device_path, str(out), timeout=300)
    if rc != 0 or not out.exists():
        raise RuntimeError(err or "adb pull failed; is the Walkman connected?")
    return out


def play(path, start: float = 0, end: float = 0) -> None:
    """Play a local file; with start/end, only that span (the trim preview)."""
    global _player
    stop()
    span = (["-ss", str(start)] if start else []) + (["-t", str(end - start)] if end > start else [])
    _player = subprocess.Popen(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", *span, str(path)],
                               creationflags=_NO_WINDOW)


def stop() -> None:
    global _player
    if _player and _player.poll() is None:
        _player.terminate()
    _player = None


def is_playing() -> bool:
    return bool(_player and _player.poll() is None)


def parse_time(text: str) -> float:
    """'1:30', '90' or '1:02:03.5' to seconds."""
    seconds = 0.0
    for part in text.strip().split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def trim(src, dest, start: float, end: float) -> None:
    """Keep start..end. FLAC is re-encoded (still lossless) so its header gets the new
    length; other formats are stream-copied so the audio isn't touched."""
    if end <= start:
        raise ValueError("End must be after start")
    r = subprocess.run(["ffmpeg", "-y", "-i", str(src), "-ss", str(start), "-to", str(end),
                        "-map", "0", "-c", "copy",
                        *(["-c:a", "flac"] if str(dest).lower().endswith(".flac") else []), str(dest)],
                       capture_output=True, timeout=300, creationflags=_NO_WINDOW)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-300:])
