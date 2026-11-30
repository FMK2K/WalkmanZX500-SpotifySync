"""Send the Walkman Skin app what the Sony session can't tell it: quality (Hi-Res badge),
favorite status and playlist membership for every track.

    python src/cli_runner.py run-tool walkman_skin_index.py

Builds {"artist|title" (lower-case): {"q": "24/96", "hr": true, "fav": false, "pl": [...]}}
from the cached snapshot + header scan + favorites/playlists plan (no device reads), and pushes
it to the app's own external files folder, which the app reads without a storage permission.
Writes one small file; touches nothing else on the device.
"""
import json
import sys
import tempfile
from pathlib import Path

import adb_transfer as adb
import library_index as li

TARGET = "/sdcard/Android/data/com.feisalk.walkmanskin/files/index.json"


def build(rows: list, members: dict) -> dict:
    out = {}
    for r in rows:
        key = f"{r.get('artist') or ''}|{r.get('title') or ''}".lower()
        m = members.get(li.device_key(r.get("_data") or ""), {})
        out[key] = {"q": li._fmt(r), "hr": li.is_hires(r), "fav": bool(m.get("favorite")),
                    "pl": m.get("playlists", [])}
    return out


def main() -> int:
    data = build(li.load(), li.memberships())
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "index.json"
        f.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        adb._adb_cmd(["shell", f"mkdir -p {adb._shell_quote(str(Path(TARGET).parent.as_posix()))}"], check=False)
        adb._adb_cmd(["push", str(f), TARGET], timeout=120, check=False)
    size = adb._adb_cmd(["shell", f"stat -c %s {TARGET}"], check=False).strip()
    print(f"[SkinIndex] {len(data)} tracks, {sum(v['hr'] for v in data.values())} Hi-Res -> {TARGET} ({size} bytes)")
    return 0 if size.isdigit() else 1


if __name__ == "__main__":
    sys.exit(main())
