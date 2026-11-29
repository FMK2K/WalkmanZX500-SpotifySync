"""Read-only library views over state/walkman_snapshot.json (never touches the device)."""
import datetime
import json

import config

SNAPSHOT = config.BASE_DIR / "walkman_snapshot.json"


def load() -> list:
    try:
        rows = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return rows if isinstance(rows, list) else []


def age() -> str:
    try:
        return datetime.datetime.fromtimestamp(SNAPSHOT.stat().st_mtime).strftime("%Y-%m-%d")
    except OSError:
        return "never"


def _fmt(r: dict) -> str:
    return (r.get("ext") or "").lstrip(".").upper()


def songs(rows: list, lossless_only: bool = False) -> list:
    return sorted((r.get("title") or "", r.get("artist") or "", r.get("album") or "",
                   _fmt(r), r.get("duration_minsec") or "", r.get("_data") or "")
                  for r in rows if not lossless_only or r.get("ext") == ".flac")


def albums(rows: list) -> list:
    grouped: dict = {}
    for r in rows:
        key = (r.get("album") or "", r.get("album_artist") or r.get("artist") or "")
        grouped.setdefault(key, []).append(r)
    return sorted((al, ar, len(rs), "/".join(sorted({_fmt(x) for x in rs})))
                  for (al, ar), rs in grouped.items())


def artists(rows: list) -> list:
    grouped: dict = {}
    for r in rows:
        grouped.setdefault(r.get("album_artist") or r.get("artist") or "", []).append(r)
    return sorted((a, len({x.get("album") for x in rs}), len(rs)) for a, rs in grouped.items())


def counts(rows: list) -> dict:
    return {"All Songs": len(rows), "Albums": len(albums(rows)), "Artists": len(artists(rows)),
            "Lossless": sum(r.get("ext") == ".flac" for r in rows)}
