"""Back up the Walkman to a PC folder, or restore files the device is missing.

  python src/cli_runner.py run-tool walkman_backup.py --dest D:/Backup --scope playlists
  python src/cli_runner.py run-tool walkman_backup.py --dest D:/Backup --restore [--execute]

Backup only reads the device. Restore is a dry run without --execute, and only ever
pushes files that are absent: it never overwrites or deletes anything on the device.
"""
import argparse
import pathlib
import posixpath
import sys

import device_inventory

INTERNAL = "/storage/emulated/0/Music"


def _roots() -> dict:
    sd = device_inventory._detect_sd_mount()
    if not sd:
        raise SystemExit("Could not find the SD card; is the Walkman connected?")
    return {"internal": INTERNAL, "sd": f"{sd}/Music"}


def _device_files(root: str) -> list:
    out = device_inventory._run_adb("shell", f"find '{root}' -type f", timeout=300)
    if not isinstance(out, str):
        raise SystemExit(f"Device listing timed out for {root}")
    return [line.strip() for line in out.splitlines() if line.startswith(root)]


def _is_in_scope(path: str, scope: str) -> bool:
    return scope == "full" or path.lower().endswith((".m3u", ".m3u8"))


def backup(dest: pathlib.Path, scope: str) -> int:
    done = failed = 0
    for label, root in _roots().items():
        files = [f for f in _device_files(root) if _is_in_scope(f, scope)]
        print(f"[Backup] {label}: {len(files)} file(s)", flush=True)
        for f in files:
            out = dest / label / posixpath.relpath(f, root)
            if out.exists():      # re-running resumes
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            part = out.with_name(out.name + ".part")   # a partial file must not count as done
            device_inventory._run_adb("pull", f, str(part), timeout=600)
            if part.exists() and part.stat().st_size:
                part.replace(out)
                done += 1
            else:
                part.unlink(missing_ok=True)
                print(f"[Backup] FAILED {f}", flush=True)
                failed += 1
    print(f"[Backup] done: {done} copied, {failed} failed", flush=True)
    return 1 if failed else 0


def restore(dest: pathlib.Path, execute: bool) -> int:
    roots, failed, pushed = _roots(), 0, 0
    for label, root in roots.items():
        local = dest / label
        if not local.is_dir():
            continue
        present = set(_device_files(root))
        for f in local.rglob("*"):
            target = posixpath.join(root, f.relative_to(local).as_posix())
            if not f.is_file() or target in present:
                continue
            print(f"[Restore] {'PUSH' if execute else 'WOULD PUSH'} {target}", flush=True)
            if execute:
                result = device_inventory._run_adb("push", str(f), target, timeout=600)
                failed += result is device_inventory._ADB_TIMED_OUT or target not in set(_device_files(posixpath.dirname(target)))
            pushed += 1
    print(f"[Restore] {pushed} missing file(s), {failed} failed"
          f"{'' if execute else ' (dry run, nothing pushed)'}", flush=True)
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True)
    ap.add_argument("--scope", choices=["playlists", "full"], default="playlists")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    dest = pathlib.Path(args.dest)
    return restore(dest, args.execute) if args.restore else backup(dest, args.scope)


if __name__ == "__main__":
    sys.exit(main())
