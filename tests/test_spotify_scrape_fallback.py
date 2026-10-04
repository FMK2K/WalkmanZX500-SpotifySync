import spotify_scrape_fallback as ssf


def test_parse_spotify_link_url_forms():
    assert ssf.parse_spotify_link(
        "https://open.spotify.com/track/7qiZfU4dY1lWllzX7mPBI3?si=abc"
    ) == ("track", "7qiZfU4dY1lWllzX7mPBI3")
    assert ssf.parse_spotify_link(
        "https://open.spotify.com/intl-de/album/1ATL5GLyefJaxhQzSPVrLX"
    ) == ("album", "1ATL5GLyefJaxhQzSPVrLX")
    assert ssf.parse_spotify_link(
        "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
    ) == ("playlist", "37i9dQZF1DXcBWIGoYBM5M")


def test_parse_spotify_link_uri_form():
    assert ssf.parse_spotify_link("spotify:track:7qiZfU4dY1lWllzX7mPBI3") == (
        "track", "7qiZfU4dY1lWllzX7mPBI3",
    )


def test_parse_spotify_link_rejects_non_spotify_and_unsupported_kind():
    assert ssf.parse_spotify_link("not a spotify link at all") is None
    assert ssf.parse_spotify_link("https://open.spotify.com/artist/06HL4z0CvFAxyc27GXpf02") is None
    assert ssf.parse_spotify_link("") is None


def test_artist_match_short_names_need_exact_match():
    assert ssf._artist_match("Rio", "Rio") is True
    assert ssf._artist_match("Rio", "Rio Da Yung OG") is False


def test_artist_match_longer_names_allow_token_overlap():
    assert ssf._artist_match("DJ Tira", "Tira") is True
    assert ssf._artist_match("Ed Sheeran", "Ed Sheeran") is True
    assert ssf._artist_match("Ed Sheeran", "Taylor Swift") is False


def test_deezer_album_lookup_prefers_real_album_over_single(monkeypatch):
    # A search for "Shape of You" should surface both the single (record_type
    # "single", nb_tracks 1) and the real studio album -- confirm the lookup
    # picks the real album, not the same-named single (the bug the sandbox
    # prototype had before this fix).
    search_resp = {
        "data": [
            {"artist": {"name": "Ed Sheeran"}, "album": {"id": 111, "title": "Shape of You"}},
            {"artist": {"name": "Ed Sheeran"}, "album": {"id": 222, "title": "÷ (Divide)"}},
        ]
    }
    album_resps = {
        111: {"title": "Shape of You", "record_type": "single", "nb_tracks": 1},
        222: {"title": "÷ (Divide)", "record_type": "album", "nb_tracks": 16},
    }

    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

        status_code = 200

    def fake_get(url, params=None, timeout=None):
        if url.endswith("/search/track"):
            return _Resp(search_resp)
        album_id = int(url.rsplit("/", 1)[-1])
        return _Resp(album_resps[album_id])

    monkeypatch.setattr(ssf.requests, "get", fake_get)
    hit = ssf._deezer_album_lookup("Ed Sheeran", "Shape of You")
    assert hit is not None
    assert hit["album_name"] == "÷ (Divide)"
    assert hit["record_type"] == "album"


def test_deezer_album_lookup_returns_none_when_no_real_album_found(monkeypatch):
    search_resp = {"data": [{"artist": {"name": "Ed Sheeran"}, "album": {"id": 111, "title": "Shape of You"}}]}
    album_resp = {"title": "Shape of You", "record_type": "single", "nb_tracks": 1}

    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            pass

        def json(self):
            return self._payload

    def fake_get(url, params=None, timeout=None):
        return _Resp(search_resp if url.endswith("/search/track") else album_resp)

    monkeypatch.setattr(ssf.requests, "get", fake_get)
    assert ssf._deezer_album_lookup("Ed Sheeran", "Shape of You") is None
