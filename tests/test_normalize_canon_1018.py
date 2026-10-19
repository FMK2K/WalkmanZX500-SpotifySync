"""2026-10-18: normalize skipped well-known albums ("no canonical tracklist")
and left many files unmatched. Album-name matching now allows Deezer subtitles
and 60-char truncation, with an album-search fallback; the title matcher
handles truncated "(feat. ...", " - Bonus" subtitles, one-letter titles."""
import walkman_album_normalize as n


def _canon(*titles):
    return [(i, t, n._fz(t)) for i, t in enumerate(titles, 1)]


def test_album_hit_subtitle_truncation_but_not_sequel():
    w = n.wd._norm
    assert n._album_hit(w("Public Displays Of Affection"), "Public Displays Of Affection: The Album")
    assert n._album_hit(w("Becoming"), "Becoming (Music from the Netflix Original Documentary)")
    assert n._album_hit(w("I Don't Like Shit, I Don't Go Outside_ An Album by Earl Swea"),
                        "I Don't Like Shit, I Don't Go Outside: An Album by Earl Sweatshirt")
    assert not n._album_hit(w("JACKBOYS"), "JACKBOYS 2")
    assert not n._album_hit(w("Slide"), "Slide Away")


def test_truncated_feat_and_dash_subtitles_match():
    c = _canon("Bring It", "Psilocybae (Millennial Love) (feat. 21 Savage, Ink & Kadhja Bonet)",
               "Lit (Bonus)", "Cantaloupe Island (Remastered 1999/Rudy Van Gelder Edition)", "At&T")
    assert n._best_canon("Psilocybae (Millennial Love) (feat. 21 Savage, Ink and Kadhj", "04", c)[0] == 2
    assert n._best_canon("Lit - Bonus", "13", c)[0] == 3
    assert n._best_canon("Cantaloupe Island - Remastered 1999_Rudy Van Gelder Edition", "01", c)[0] == 4
    assert n._best_canon("AtandT", "01", c)[0] == 5


def test_one_letter_titles_exact_only():
    c = _canon("i", "u", "Alright")
    assert n._best_canon("u", "01", c)[0] == 2
    assert n._best_canon("x", "01", c) == (None, None)


def test_a_mix_never_matches_the_original():
    c = _canon("Be Without You")
    assert n._best_canon("Be Without You - Kendu Mix", "04", c) == (None, None)


def test_unmatched_same_title_dedups_only_format_pairs_or_same_number():
    keep = "Sade - The Ultimate Collection - 09 Sade (Version).flac"
    assert not n._unmatched_dup("Sade - The Ultimate Collection - CD2 - 14 Sade (Remix).flac", keep)
    assert not n._unmatched_dup("Central Cee - Commitment Issues - 03 Loading.flac",
                                "Central Cee - Commitment Issues - 01 Loading.flac")
    assert n._unmatched_dup("A - B - 03 Skit.mp3", "A - B - 07 Skit.flac")
    assert n._unmatched_dup("A - B - 03 Skit.mp3", "A - B - 03 Skit.mp3")
