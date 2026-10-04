import walkman_link_sync as wls


def _track(id_="t1", title="Song", artist="Artist", album="", duration_ms=0):
    return {
        "id": id_, "title": title, "artists": [artist], "artist": artist,
        "album": album, "album_id": "", "album_artist": artist,
        "spotify_year": "2020", "track_number": "1", "disc_number": "1",
        "compilation": False, "genre": "", "release_year": "", "is_liked": False,
        "isrc": "", "album_image": "", "duration_ms": duration_ms,
    }


def test_resolve_falls_back_when_primary_raises(monkeypatch):
    monkeypatch.setattr(wls, "_fetch_primary", lambda kind, sid: (_ for _ in ()).throw(RuntimeError("no creds")))
    monkeypatch.setattr(wls.fallback, "resolve_link", lambda kind, sid: {"ok": True, "tracks": [], "warnings": [], "name": "x"})
    result, source = wls.resolve("track", "abc")
    assert source == "scrape-fallback"
    assert result["ok"] is True


def test_resolve_uses_primary_when_it_succeeds(monkeypatch):
    monkeypatch.setattr(wls, "_fetch_primary", lambda kind, sid: {"ok": True, "tracks": [], "warnings": [], "name": "x"})
    result, source = wls.resolve("track", "abc")
    assert source == "spotipy"


def test_resolve_force_fallback_skips_primary(monkeypatch):
    called = []
    monkeypatch.setattr(wls, "_fetch_primary", lambda kind, sid: called.append(1))
    monkeypatch.setattr(wls.fallback, "resolve_link", lambda kind, sid: {"ok": True, "tracks": [], "warnings": [], "name": "x"})
    wls.resolve("track", "abc", force_fallback=True)
    assert called == []


def test_blank_album_guard_defaults_to_title(monkeypatch, capsys):
    track = _track(album="")  # only the scrape fallback ever produces this
    monkeypatch.setattr(wls, "resolve", lambda kind, sid, force_fallback=False: (
        {"ok": True, "tracks": [track], "warnings": [], "name": "Song"}, "scrape-fallback"
    ))
    monkeypatch.setattr(wls, "_resolve_to_device", lambda tracks: [{"artist": "Artist", "title": "Song"}])
    rc = wls.sync_link("https://open.spotify.com/track/abc", dry_run=True)
    assert rc == 0
    out = capsys.readouterr().out
    assert "[Song]" in out  # album defaulted to the track's own title


def test_resolve_to_device_matches_by_normalized_artist_title(monkeypatch):
    files = [{"storage": "SD card", "parts": ["Music", "Artist - Song"],
              "filename": "Artist - Song - 01 Song.mp3"}]
    monkeypatch.setattr(wls.wd, "_bulk_device_scan", lambda storages: (files, {}))
    monkeypatch.setattr(wls.wd, "_default_storages", lambda: ["SD card"])
    resolved = wls._resolve_to_device([_track(title="Song", artist="Artist")])
    assert resolved[0].get("device") is not None


def test_duration_matches_accepts_close_rejects_far():
    assert wls._duration_matches(180.0, 182_000) is True       # 2s off -- fine
    assert wls._duration_matches(60.0, 182_000) is False       # a totally different song
    assert wls._duration_matches(None, 182_000) is True        # couldn't read -- fail open
    assert wls._duration_matches(60.0, 0) is True              # no reference -- fail open


def test_resolve_to_device_rejects_text_match_with_wrong_duration(monkeypatch):
    files = [{"storage": "SD card", "parts": ["Music", "Artist - Song"],
              "filename": "Artist - Song - 01 Song.mp3"}]
    monkeypatch.setattr(wls.wd, "_bulk_device_scan", lambda storages: (files, {}))
    monkeypatch.setattr(wls.wd, "_default_storages", lambda: ["SD card"])
    monkeypatch.setattr(wls.adb, "read_file_header_from_device", lambda **kw: kw["dest_local"].write_bytes(b"x") or True)
    monkeypatch.setattr(wls, "_local_duration_s", lambda path: 60.0)  # real file is 1 min
    resolved = wls._resolve_to_device([_track(title="Song", artist="Artist", duration_ms=240_000)])  # expect 4 min
    assert resolved[0].get("device") is None  # name matched, duration didn't -- rejected


def test_retag_existing_on_device_aborts_on_duration_mismatch(monkeypatch):
    ref = {"storage": "SD card", "parts": ["Music", "Artist - Album"], "filename": "01 Song.mp3"}

    def fake_pull(src_parts, filename, dest_local, device_name, storage_name):
        dest_local.write_bytes(b"fake-audio")
        return True

    monkeypatch.setattr(wls.adb, "read_file_from_device", fake_pull)
    monkeypatch.setattr(wls, "_local_duration_s", lambda path: 60.0)
    tag_called = []
    monkeypatch.setattr(wls.downloader, "_tag_file", lambda path, track: tag_called.append(1) or path)

    ok = wls._retag_existing_on_device(ref, _track(duration_ms=240_000))
    assert ok is False
    assert tag_called == []  # never touched the file's tags


def test_write_playlist_m3u8_skips_push_when_nothing_matched(monkeypatch):
    monkeypatch.setattr(wls, "_resolve_to_device", lambda tracks: [{"artist": "A", "title": "B"}])
    called = []
    monkeypatch.setattr(wls.adb, "write_text_file_to_device", lambda **kw: called.append(kw))
    wls._write_playlist_m3u8("My Playlist", [_track()], "SD card")
    assert called == []


def test_retag_existing_on_device_pulls_tags_and_pushes_back(monkeypatch, tmp_path):
    ref = {"storage": "SD card", "parts": ["Music", "Artist - Album"], "filename": "01 Song.mp3"}

    def fake_pull(src_parts, filename, dest_local, device_name, storage_name):
        dest_local.write_bytes(b"fake-audio")  # file must exist for the ok+exists check
        return True

    tagged_calls = []
    monkeypatch.setattr(wls.adb, "read_file_from_device", fake_pull)
    monkeypatch.setattr(wls.downloader, "_tag_file", lambda path, track: tagged_calls.append(track) or path)
    pushed = []
    monkeypatch.setattr(wls.adb, "copy_file_to_device", lambda **kw: pushed.append(kw) or True)

    ok = wls._retag_existing_on_device(ref, _track(title="Song", artist="Artist", album="Album"))
    assert ok is True
    assert len(tagged_calls) == 1
    assert pushed[0]["overwrite"] is True
    assert pushed[0]["dest_parts"] == ref["parts"]


def test_retag_existing_on_device_stashes_recovery_copy_on_push_failure(monkeypatch, tmp_path):
    ref = {"storage": "SD card", "parts": ["Music", "Artist - Album"], "filename": "01 Song.mp3"}

    def fake_pull(src_parts, filename, dest_local, device_name, storage_name):
        dest_local.write_bytes(b"fake-audio")
        return True

    monkeypatch.setattr(wls.adb, "read_file_from_device", fake_pull)
    monkeypatch.setattr(wls.downloader, "_tag_file", lambda path, track: path)
    monkeypatch.setattr(wls.adb, "copy_file_to_device", lambda **kw: False)  # push fails
    monkeypatch.setattr(wls.config, "BASE_DIR", tmp_path)

    ok = wls._retag_existing_on_device(ref, _track())
    assert ok is False
    assert (tmp_path / "link_sync_retag_recovery" / ref["filename"]).exists()


def test_retag_existing_on_device_returns_false_when_pull_fails(monkeypatch):
    ref = {"storage": "SD card", "parts": ["Music", "Artist - Album"], "filename": "01 Song.mp3"}
    monkeypatch.setattr(wls.adb, "read_file_from_device", lambda **kw: False)
    assert wls._retag_existing_on_device(ref, _track()) is False


def test_sync_link_retags_present_tracks_and_only_downloads_the_missing_ones(monkeypatch):
    present = _track(id_="p1", title="Present Song", artist="Artist")
    missing = _track(id_="m1", title="Missing Song", artist="Artist")
    monkeypatch.setattr(wls, "resolve", lambda kind, sid, force_fallback=False: (
        {"ok": True, "tracks": [present, missing], "warnings": [], "name": "Album"}, "scrape-fallback"
    ))
    monkeypatch.setattr(wls.gc, "enrich_metadata", lambda tracks: {})
    monkeypatch.setattr(wls, "_resolve_to_device", lambda tracks: [
        {"artist": "Artist", "title": "Present Song", "device": {"storage": "SD", "parts": [], "filename": "x.mp3"}},
        {"artist": "Artist", "title": "Missing Song"},
    ])
    retagged = []
    monkeypatch.setattr(wls, "_retag_existing_on_device", lambda ref, t: retagged.append(t["id"]) or True)
    downloaded = []
    monkeypatch.setattr(wls.downloader, "run_downloads", lambda track_map, *a, **kw: (
        downloaded.append(track_map) or {"downloaded": 1, "failed": 0, "albums": 1,
                                          "transfer_ok": 1, "transfer_fail": 0}
    ))

    rc = wls.sync_link("https://open.spotify.com/album/abc")
    assert rc == 0
    assert retagged == ["p1"]  # only the already-present track was retagged
    assert len(downloaded) == 1
    downloaded_ids = [t["id"] for t in list(downloaded[0].values())[0]]
    assert downloaded_ids == ["m1"]  # only the missing track went to run_downloads
