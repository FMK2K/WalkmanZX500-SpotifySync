"""Post-transfer verification (size + SHA-256) in mk37_wiring. ADB is mocked; nothing touches a device."""
import hashlib

import pytest

import adb_transfer
import mk37_wiring as w

ROOTS = {"SD card": "/storage/4A21-0000", "Internal shared storage": "/storage/emulated/0"}


@pytest.fixture
def song(tmp_path):
    p = tmp_path / "01 Song.flac"
    p.write_bytes(b"x" * 5000)
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def device(monkeypatch):
    state = {"out": "", "cmds": []}

    def fake(args, check=False):
        state["cmds"].append(args[-1])
        return state["out"]
    monkeypatch.setattr(adb_transfer, "_get_storage_path", ROOTS.get)
    monkeypatch.setattr(adb_transfer, "_adb_cmd", fake)
    return state


def test_sha_match(song, device):
    p, h = song
    device["out"] = f"5000\n{h}  /x\n"
    assert w._verify_on_device(str(p), "Music/A/01 Song.flac", storage_name="SD card") == "SHA256"
    assert "'/storage/4A21-0000/Music/A/01 Song.flac'" in device["cmds"][0]


def test_sha_mismatch(song, device):
    p, _ = song
    device["out"] = "5000\n" + "0" * 64 + "  /x\n"
    assert w._verify_on_device(str(p), "Music/A/01 Song.flac", storage_name="SD card") == "MISMATCH"


def test_no_sha_tool_falls_back_to_size(song, device):
    p, _ = song
    device["out"] = "5000\nNOSHA\n"
    assert w._verify_on_device(str(p), "Music/A/01 Song.flac", storage_name="SD card") == "SIZE"


@pytest.mark.parametrize("out,want", [("4999\nNOSHA\n", "MISMATCH"), ("", "ABSENT"),
                                      ("stat: No such file\n", "ABSENT")])
def test_size_and_absent(song, device, out, want):
    p, _ = song
    device["out"] = out
    assert w._verify_on_device(str(p), "Music/A/01 Song.flac", storage_name="SD card") == want


def test_internal_storage_path(song, device):
    p, h = song
    device["out"] = f"5000\n{h}\n"
    assert w._verify_on_device(str(p), "Music/A/01 Song.flac", storage_name="Internal shared storage") == "SHA256"
    assert "'/storage/emulated/0/Music/A/01 Song.flac'" in device["cmds"][0]


def test_wrapper_verifies_on_the_copy_target_storage(song, device):
    p, h = song
    device["out"] = f"5000\n{h}\n"
    r = w.transfer_via_legacy_with_quorum(lambda **kw: None, src=p, dest_parts=["Music", "A"],
                                          storage_name="Internal shared storage",
                                          source_local_path=str(p), device_relpath="Music/A/01 Song.flac")
    assert r["completed"] and r["effective_tier"] == "SHA256"
    assert "/storage/emulated/0/" in device["cmds"][0]


def test_wrapper_reports_verify_failure(song, device):
    p, _ = song
    device["out"] = ""
    r = w.transfer_via_legacy_with_quorum(lambda **kw: None, storage_name="SD card",
                                          source_local_path=str(p), device_relpath="Music/A/01 Song.flac")
    assert r["accepted"] and not r["completed"] and r["effective_tier"] == "ABSENT"


def test_wrapper_transport_failure(song, device):
    r = w.transfer_via_legacy_with_quorum(lambda **kw: False, source_local_path="x", device_relpath="y")
    assert not r["completed"] and r["effective_tier"] == "UNTRUSTED" and device["cmds"] == []
