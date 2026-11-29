"""The one guarded way to delete a file on the Walkman (over ADB).

delete(path, hard=False, reason=...) -> True when the file is no longer at `path`.
  soft (default): move it into <root>/Music/.deleted/<same subfolders>/
  hard=True:      rm -f, one file only

Refused: paths outside a storage root, "..", directories, files already in .deleted/ (unless hard), and
favorited / playlisted / just-written files (unless allow_protected=True).
Every attempt is appended to state/device_delete_journal.jsonl.
"""
import json
import re
import time

import adb_transfer as adb
import config

_ROOT = re.compile(r"^(/storage/emulated/0|/sdcard|/storage/[^/]+)/(.+)$")
JOURNAL = config.STATE_DIR / "device_delete_journal.jsonl"


def _protected(storage: str, rel: str) -> bool:
    import walkman_dedup as wd
    key = f"{storage}/{rel}"
    with wd._PROTECTED_LOCK:
        if key in wd._PROTECTED_PATHS:
            return True
    return key in wd._load_favplaylist_protected_paths()


def _journal(**row) -> None:
    try:
        with JOURNAL.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def delete(path: str, *, reason: str, hard: bool = False, allow_protected: bool = False) -> bool:
    music = getattr(config, "MUSIC_ROOT", "Music")
    trash = getattr(config, "DEDUP_SOFT_DELETE_FOLDER", ".deleted")
    m = _ROOT.match(path or "")
    refused = None
    if not m or path.endswith("/") or ".." in path.split("/"):
        refused = "not a file path under a storage root"
    else:
        root, rel = m.groups()
        storage = "Internal shared storage" if root in ("/storage/emulated/0", "/sdcard") else "SD card"
        in_trash = rel.startswith(f"{music}/{trash}/")
        if in_trash and not hard:
            refused = "already in .deleted/ (pass hard=True)"
        elif not allow_protected and _protected(storage, rel):
            refused = "favorited, playlisted or just written"
    if refused:
        _journal(path=path, mode="hard" if hard else "soft", reason=reason, result="refused", why=refused)
        return False

    q = adb._shell_quote
    if hard:
        action = f"rm -f {q(path)}"
    else:
        sub = rel[len(music) + 1:] if rel.startswith(music + "/") else rel
        dest = f"{root}/{music}/{trash}/{sub}"
        action = f"mkdir -p {q(dest.rsplit('/', 1)[0])} && mv -f {q(path)} {q(dest)}"
    cmd = (f"if [ -d {q(path)} ]; then echo IS_DIR; elif [ ! -e {q(path)} ]; then echo ABSENT; "
           f"else {action} && echo DEL_OK; fi")
    try:
        out, err = adb._adb_cmd(["shell", "sh", "-c", cmd], check=False) or "", ""
    except Exception as e:   # a dropped ADB link must not kill a long run mid-move
        out, err = "", f"{type(e).__name__}: {e}"
    result = next((w for w in ("DEL_OK", "ABSENT", "IS_DIR") if w in out), "failed")
    _journal(path=path, mode="hard" if hard else "soft", reason=reason, result=result, **({"error": err} if err else {}))
    return result in ("DEL_OK", "ABSENT")
