"""Task 46 — wrong-track download gate.

Every REJECT case is a real wrong download from the 2026-10-15 GUI audit
(GUI_Audit_10.15.26.txt); every ACCEPT case is a real correct download from
the same run (or a format variant of one).
"""
import io
import json
import pathlib
import types

import pytest

import downloader as dl

# (want artist, want title, file tag artist, file tag title)
REJECT_TAGGED = [
    ("Travis Scott", "JACKBOYS", "Travis Scott", "DUMBO"),
    ("Freddie Gibbs", "Outro", "Freddie Gibbs", "Automatic"),
    ("The Alchemist", "Alan", "Freddie Gibbs", "Jean Claude"),
    ("Masego", "Lady Lady", "Masego", "Prone"),
    ("La sonorience", "LIBRE (feat. sang y sangre)", "Boki", "libre"),
    ("Tyler, The Creator", "Burger", "Tyler, The Creator",
     "JUGGERNAUT (feat. Lil Uzi Vert & Pharrell Williams)"),
    ("Stevie Wonder", "As", "Stevie Wonder", "Ask Me"),   # word boundary, not substring
]
# yt-dlp output is untagged: the stem is the YouTube video title
REJECT_UNTAGGED = [
    ("P-Square", "Hey Mama", "P-Square - Jaiye (Ihe Geme) [Official Video]"),
    ("P-Square", "Catch Your Fever", "Flavour - Sexy Rosey feat. P-Square (Official Video)"),
    ("P-Square", "Woman (Bonus)", "PSquare - Bank Alert [Official Video]"),
    ("P-Square", "Nowhere To Go", "P-Square - Forever"),
    ("P-Square", "Broke Land", "P Square - Taste the Money (Testimony) [Official Video]"),
]
ACCEPT_TAGGED = [
    ("Freddie Gibbs", "Obrigado", "Freddie Gibbs", "Obrigado"),
    ("Platina Jazz", 'Zen Zen Zense (From "Your Name") [feat. Josefine Wassler]',
     "Platina Jazz", 'Zen Zen Zense (From "Your Name") [feat. Josefine Wassler]'),
    ("Michael Jackson", "You Rock My World", "Michael Jackson", "You Rock My World (Radio Edit)"),
    ("Kamaal Williams", "Catch The Loop (Album Version)", "Kamaal Williams", "Catch The Loop"),
    ("Harold Melvin and The Blue Notes", "I Miss You (feat. Teddy Pendergrass)",
     "Harold Melvin & The Blue Notes", "I Miss You"),
    ("Mellow and Sleazy", "Wenza Kanjani (feat. 2woshort, TNK MusiQ & BoontleRSA)",
     "Mellow & Sleazy", "Wenza Kanjani"),
    ("Chance the Rapper", "Juice", "Chance The Rapper", "Juice (Explicit)"),
    ("Stevie Wonder", "As", "Stevie Wonder", "As"),
    ("Tyler, The Creator", "See You Again (feat. Kali Uchis)",
     "Tyler, The Creator, Kali Uchis", "See You Again"),
    ("Cybereality", "滞在を楽しむ", "Cybereality", "滞在を楽しむ"),   # non-Latin: can't judge
]


def _fake_mutagen(monkeypatch, artist="", title="", length=0.0):
    tags = {}
    if artist:
        tags["artist"] = [artist]
    if title:
        tags["title"] = [title]
    obj = types.SimpleNamespace(tags=tags or None, info=types.SimpleNamespace(length=length))
    monkeypatch.setattr(dl, "MutagenFile", lambda *a, **k: obj)


@pytest.mark.parametrize("artist,title,f_artist,f_title", REJECT_TAGGED)
def test_rejects_real_wrong_tracks(monkeypatch, artist, title, f_artist, f_title):
    _fake_mutagen(monkeypatch, f_artist, f_title)
    assert dl._wrong_track_reason(pathlib.Path("x.mp3"), artist, title, 0)


@pytest.mark.parametrize("artist,title,stem", REJECT_UNTAGGED)
def test_rejects_untagged_ytdlp_videos(monkeypatch, artist, title, stem):
    _fake_mutagen(monkeypatch)
    assert dl._wrong_track_reason(pathlib.Path(stem + ".mp3"), artist, title, 0)


@pytest.mark.parametrize("artist,title,f_artist,f_title", ACCEPT_TAGGED)
def test_accepts_real_right_tracks(monkeypatch, artist, title, f_artist, f_title):
    _fake_mutagen(monkeypatch, f_artist, f_title)
    assert dl._wrong_track_reason(pathlib.Path("x.mp3"), artist, title, 0) is None


def test_accepts_untagged_right_video(monkeypatch):
    _fake_mutagen(monkeypatch)
    p = pathlib.Path("P-Square - Hey Mama (Official Video).mp3")
    assert dl._wrong_track_reason(p, "P-Square", "Hey Mama", 0) is None


def test_duration_gate(monkeypatch):
    # JACKBOYS: Deezer ref 46s, the bad local file was 328.6s
    _fake_mutagen(monkeypatch, "Travis Scott", "JACKBOYS", 328.6)
    assert "length" in dl._wrong_track_reason(pathlib.Path("x.mp3"), "Travis Scott", "JACKBOYS", 46_000)
    _fake_mutagen(monkeypatch, "Freddie Gibbs", "Obrigado", 150.0)
    assert dl._wrong_track_reason(pathlib.Path("x.mp3"), "Freddie Gibbs", "Obrigado", 153_000) is None
    # no reference duration -> no length check
    _fake_mutagen(monkeypatch, "Travis Scott", "JACKBOYS", 328.6)
    assert dl._wrong_track_reason(pathlib.Path("x.mp3"), "Travis Scott", "JACKBOYS", 0) is None


def _fake_deezer(monkeypatch, items):
    import urllib.request
    body = json.dumps({"data": items}).encode()

    class _R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _R(body))


def _item(i, title, artist="Travis Scott", dur=0):
    return {"id": i, "title": title, "artist": {"name": artist}, "duration": dur}


def test_deezer_skips_wrong_top_hit(monkeypatch):
    _fake_deezer(monkeypatch, [_item(1, "DUMBO"), _item(2, "JACKBOYS")])
    assert dl._deezer_search_track_url("Travis Scott", "JACKBOYS").endswith("/2")


def test_deezer_no_match_returns_none(monkeypatch):
    _fake_deezer(monkeypatch, [_item(1, "DUMBO"), _item(2, "GANG GANG")])
    assert dl._deezer_search_track_url("Travis Scott", "JACKBOYS") is None


def test_deezer_prefers_nearest_duration(monkeypatch):
    _fake_deezer(monkeypatch, [_item(1, "JACKBOYS", dur=300), _item(2, "JACKBOYS", dur=46)])
    assert dl._deezer_search_track_url("Travis Scott", "JACKBOYS", 46_000).endswith("/2")


def test_mislabel_pending_carries_ref_duration():
    src = pathlib.Path(dl.__file__).with_name("duration_verify_categorize.py").read_text(encoding="utf-8")
    assert '"ref_s": e.get("reference_duration_s")' in src
    src = pathlib.Path(dl.__file__).with_name("mislabel_redownload.py").read_text(encoding="utf-8")
    assert 't["duration_ms"]' in src
