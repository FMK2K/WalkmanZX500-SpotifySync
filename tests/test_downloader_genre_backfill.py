import downloader as dl


def test_genre_by_title_lookup_backfills_when_present():
    missing_tracks = [
        {"title": "NDA", "genre": "Afrobeats"},
        {"title": "SHEGE", "genre": ""},  # no genre resolved -- excluded
    ]
    lookup = dl._build_genre_by_title_lookup(missing_tracks)
    assert lookup[dl._norm_title("NDA")] == "Afrobeats"
    assert dl._norm_title("SHEGE") not in lookup


def test_genre_by_title_lookup_empty_when_nothing_preresolved():
    # the normal bulk-sync path never sets genre on missing_tracks -- this
    # must stay empty so album-wise downloads behave exactly as before
    missing_tracks = [{"title": "NDA", "genre": ""}, {"title": "SHEGE"}]
    assert dl._build_genre_by_title_lookup(missing_tracks) == {}
