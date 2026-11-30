"""Playlist editor + favorites queue (Phase 4) over state/favorites_playlists_plan.json.

The plan is the single source of truth the existing tools already use:
  - walkman_playlist_import writes each playlist to the device as an .m3u8 (the Sony app imports
    it on its next "Update database" rescan),
  - walkman_favplaylist_apply stars every favorite in the plan by UI automation (the star is a
    toggle, so it checks before tapping),
  - walkman_dedup protects every file the plan names from deletion.
So editing the plan here feeds all three without a new path. Saves keep a .bak of the last version.
"""
import json

import config
import tag_edit

PLAN = config.STATE_DIR / "favorites_playlists_plan.json"


def load() -> dict:
    try:
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        plan = {}
    plan.setdefault("favorites", {}).setdefault("resolved", [])
    plan.setdefault("playlists", {})
    return plan


def save(plan: dict) -> None:
    for sec in [plan["favorites"], *plan["playlists"].values()]:
        sec["resolved_count"] = len(sec.get("resolved", []))
    if PLAN.exists():
        PLAN.with_suffix(".json.bak").write_text(PLAN.read_text(encoding="utf-8"), encoding="utf-8")
    tmp = PLAN.with_suffix(".tmp")
    tmp.write_text(json.dumps(plan, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(PLAN)


def entry(row: dict) -> dict:
    """A plan entry for one snapshot row (same shape the resolver writes)."""
    storage, parts, name = tag_edit.device_target(row["_data"])
    return {"artist": row.get("artist") or "", "title": row.get("title") or "", "album": row.get("album") or "",
            "device": {"storage": storage, "parts": parts, "filename": name,
                       "album_folder": parts[-1] if parts else ""}}


def key(e: dict) -> str:
    d = e.get("device") or {}
    return "/".join([d.get("storage", ""), *d.get("parts", []), d.get("filename", "")])


def tracks(plan: dict, name: str) -> list:
    return plan["playlists"].setdefault(name, {"resolved": [], "missing": []})["resolved"]


def add(plan: dict, name: str, rows: list) -> int:
    lst = tracks(plan, name)
    lst.extend(entry(r) for r in rows)
    return len(rows)


def move(lst: list, i: int, to: int) -> int:
    to = max(0, min(len(lst) - 1, to))
    lst.insert(to, lst.pop(i))
    return to


def dedupe(lst: list) -> int:
    """Drop repeated files, keeping each one's first position. Returns how many were removed."""
    seen, out = set(), []
    for e in lst:
        if key(e) not in seen:
            seen.add(key(e))
            out.append(e)
    removed = len(lst) - len(out)
    lst[:] = out
    return removed


def is_favorite(plan: dict, row: dict) -> bool:
    k = key(entry(row))
    return any(key(e) == k for e in plan["favorites"]["resolved"])


def queue_favorite(plan: dict, row: dict) -> bool:
    """Add to the favorites plan (starred on the next favorites run). False if already there."""
    if is_favorite(plan, row):
        return False
    plan["favorites"]["resolved"].append(entry(row))
    return True


def unqueue_favorite(plan: dict, row: dict) -> bool:
    """Remove from the plan. The favorites run never un-stars, so a star already on the device stays
    until it is tapped off on the Walkman; the plan just stops protecting and re-applying it."""
    k, fav = key(entry(row)), plan["favorites"]["resolved"]
    keep = [e for e in fav if key(e) != k]
    changed = len(keep) != len(fav)
    fav[:] = keep
    return changed


def push_playlist(plan: dict, name: str, storage: str = "SD card") -> None:
    """Write one playlist's .m3u8 to the device (the Sony app imports it on its next rescan)."""
    import adb_transfer as adb
    import walkman_playlist_import as wpi
    adb.write_text_file_to_device(content=wpi.build_m3u8(tracks(plan, name)), dest_parts=[config.MUSIC_ROOT],
                                  filename=wpi._sanitize(name) + ".m3u8", device_name=config.DEVICE_NAME,
                                  storage_name=storage)
