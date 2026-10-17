"""2026-10-17: multi-disc Deezer albums restart track_position per disc, so
normalize put N95 (disc 1 #2) and Crown (disc 2 #2) in one slot and
hard-deleted one. fetch_album_tracklist must number album-wide and not
truncate at Deezer's 25-item page."""
import album_completeness as ac
import walkman_album_normalize as n


class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return {"data": self._d}


def _fake_get(items, seen):
    def get(url, params=None, timeout=None):
        seen.append(params)
        return _Resp(items)
    return get


def test_multidisc_positions_are_album_wide(monkeypatch):
    items = [{"title": t, "track_position": p, "duration": 1}
             for t, p in [("United In Grief", 1), ("N95", 2),
                          ("Count Me Out", 1), ("Crown", 2)]]
    seen = []
    monkeypatch.setattr("requests.get", _fake_get(items, seen))
    tl = ac.fetch_album_tracklist("x")
    assert [t["track_number"] for t in tl] == [1, 2, 3, 4]
    assert seen[0]["limit"] >= 100

    canon = [(t["track_number"], t["title"], n._fz(t["title"])) for t in tl]
    assert n._best_canon("N95", "02", canon) == (2, "N95")
    assert n._best_canon("Crown", "02", canon) == (4, "Crown")
