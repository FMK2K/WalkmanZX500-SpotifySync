"""Every button and option in the pre-redesign GUI must still exist."""
import collections
import json

import pytest

import gui_snapshot


@pytest.fixture(scope="module")
def app():
    # One window, like the real app: a second Tk in this process intermittently fails to init.
    import main
    window = main.App()
    window._ensure_tools()   # tool pages build just after first paint; build them now
    yield window
    window.destroy()


def test_window_is_shown(app):
    app.update()
    assert app.state() != "withdrawn" and app.winfo_viewable()


def test_no_gui_feature_lost(app):
    old = collections.Counter(json.loads(gui_snapshot.BASELINE.read_text(encoding="utf-8")))
    missing = old - collections.Counter(gui_snapshot.live_labels(app))
    # The Tools toggle is replaced by the sidebar.
    assert missing == collections.Counter({"🔧 Tools ▶": 1})


def test_link_storage_and_library_paths(app):
    import main
    app._link_format.set("Hi-Res FLAC (24-bit)")
    app._link_miss.set("If unavailable: skip track")
    assert app._link_args() == ["--format", "hires", "--on-miss", "skip"]
    app._link_url.insert(0, "https://open.spotify.com/track/x")
    assert app._ask_spotify_link() == "https://open.spotify.com/track/x"

    app._show_storage("SD card", "Filesystem Size Used Avail Use% Mounted\n/dev/x 238G 119G 119G 50% /s\n")
    assert app._storage_cards["SD card"][1].get() == "119G used of 238G, 119G available"
    app._show_storage("SD card", "garbage")
    assert "Could not" in app._storage_cards["SD card"][1].get()

    for name in main.LIBRARY_VIEWS:
        app._show_page(name)
        assert app._pages[name].winfo_children()
    assert set(main.SECTION_PAGES.values()) <= set(app._pages)
