"""Requested download format: what counts as delivered, and honest down-conversion.

Checks the real audio stream with mutagen, never the extension. Converts only
downward (lossless -> lossy): lossy -> FLAC would fake quality, so it never happens.
"""
import asyncio
import hashlib
import logging
import os
import pathlib
import re
import shutil
import subprocess
import tomllib

import mutagen

import config

log = logging.getLogger(__name__)

FORMATS = {
    "best":    "Best available",
    "hires":   "Hi-Res FLAC (24-bit)",
    "cd":      "FLAC CD quality",
    "mp3_320": "MP3 320 kbps",
    "aac":     "AAC / M4A",
}
QOBUZ_QUALITY = {"hires": 4, "cd": 2, "mp3_320": 1, "aac": 2}
_ENCODE = {
    "mp3_320": (".mp3", ["-codec:a", "libmp3lame", "-b:a", "320k"]),
    "aac":     (".m4a", ["-codec:a", "aac", "-b:a", "256k"]),
}
REPORT: list = []   # (title, requested, delivered) per track, read by walkman_link_sync


def current() -> str:
    return getattr(config, "DOWNLOAD_TARGET_FORMAT", "best")


def on_miss() -> str:
    return getattr(config, "DOWNLOAD_ON_MISS", "keep")


def probe(path) -> dict:
    """{'codec','bits','rate','kbps'} of the actual stream; {} if unreadable."""
    try:
        f = mutagen.File(str(path))
        i = f.info
    except Exception:
        return {}
    name = type(f).__name__.lower()
    codec = getattr(i, "codec", "") or ""
    if "flac" in name:
        codec = "flac"
    elif "mp3" in name:
        codec = "mp3"
    elif codec.startswith("mp4a"):
        codec = "aac"
    return {"codec": codec, "bits": getattr(i, "bits_per_sample", 0) or 0,
            "rate": getattr(i, "sample_rate", 0) or 0,
            "kbps": (getattr(i, "bitrate", 0) or 0) // 1000}


def is_lossless(info: dict) -> bool:
    return info.get("codec") in ("flac", "alac")


def meets(info: dict, fmt: str) -> bool:
    if fmt == "best":
        return True
    if fmt == "hires":
        return info.get("codec") == "flac" and info.get("bits", 0) >= 24
    if fmt == "cd":
        return info.get("codec") == "flac" and info.get("bits", 0) >= 16
    if fmt == "mp3_320":
        return is_lossless(info) or (info.get("codec") == "mp3" and info.get("kbps", 0) >= 315)
    if fmt == "aac":
        return is_lossless(info) or info.get("codec") == "aac"
    return False


def rank(info: dict) -> tuple:
    return (is_lossless(info), info.get("bits", 0), info.get("rate", 0), info.get("kbps", 0))


def describe(info: dict) -> str:
    if not info:
        return "nothing"
    if is_lossless(info):
        return f"{info['codec'].upper()} {info['bits']}-bit/{info['rate'] / 1000:g}kHz"
    return f"{info.get('codec', '?').upper()} {info.get('kbps', 0)}kbps"


def convert(path: pathlib.Path, fmt: str, info: dict) -> pathlib.Path:
    """Encode lossless down to a requested lossy format. Keeps the original on failure."""
    if fmt not in _ENCODE or not is_lossless(info):
        return path
    ext, args = _ENCODE[fmt]
    out = path.with_suffix(ext)
    r = subprocess.run(["ffmpeg", "-y", "-i", str(path), "-vn", "-map_metadata", "0", *args, str(out)],
                       capture_output=True, timeout=300)
    if r.returncode or not out.exists():
        log.warning(f"  [Format] ffmpeg failed for {path.name}; keeping {describe(info)}")
        return path
    path.unlink()
    return out


def note(title: str, delivered: str) -> None:
    REPORT.append((title, FORMATS.get(current(), current()), delivered))


def _qobuz_config() -> pathlib.Path:
    return pathlib.Path(os.environ.get("APPDATA", "")) / "streamrip" / "config.toml"


def _with_qobuz_login(text: str, user: str, secret: str, use_token: bool) -> str:
    """config.toml text with the [qobuz] login replaced. streamrip stores an md5, not the password."""
    sec = re.search(r"^\[qobuz\].*?(?=^\[tidal\])", text, re.S | re.M)
    value = secret if use_token else hashlib.md5(secret.encode()).hexdigest()
    body = sec.group(0)
    for key, val in (("use_auth_token", str(use_token).lower()), ("email_or_userid", f'"{user}"'),
                     ("password_or_token", f'"{value}"')):
        body = re.sub(rf"^{key} = .*$", lambda _: f"{key} = {val}", body, flags=re.M)
    return text[:sec.start()] + body + text[sec.end():]


def _qobuz_check(cfg_path: str) -> str:
    """Log in with this config; returns the account's plan name."""
    from streamrip.client import QobuzClient
    from streamrip.config import Config

    async def run():
        client = QobuzClient(Config(cfg_path))
        try:
            await client.login()
            return "Qobuz login accepted"
        finally:
            if getattr(client, "session", None):
                await client.session.close()

    return asyncio.run(run())


def qobuz_login(user: str, secret: str, use_token: bool) -> tuple:
    """Test a login on a temp copy; the real config changes only if Qobuz accepts it."""
    cfg = _qobuz_config()
    trial = cfg.with_suffix(".trial.toml")
    new_text = _with_qobuz_login(cfg.read_text(encoding="utf-8"), user, secret, use_token)
    trial.write_text(new_text, encoding="utf-8")
    try:
        message = _qobuz_check(str(trial))
    except Exception as e:
        return False, f"Qobuz refused the login ({type(e).__name__}). Nothing was saved."
    finally:
        trial.unlink(missing_ok=True)
    cfg.write_text(new_text, encoding="utf-8")
    return True, message


def qobuz_ready() -> bool:
    """rip installed and a Qobuz login present in streamrip's own config."""
    cfg = _qobuz_config()
    try:
        q = tomllib.loads(cfg.read_text(encoding="utf-8"))["qobuz"]
    except Exception:
        return False
    return bool(shutil.which("rip") and q.get("email_or_userid") and q.get("password_or_token"))
