import spiral_orchestrator as so


def test_actionable_count_sums_every_known_stage_summary_line():
    # 2026-10-13: "repeat until clean" -- each tool-stage script already
    # prints a plain summary line; _actionable_count() sums whichever of
    # them appear in a stage's captured stdout, so the pass loop knows
    # whether to keep going. One representative line per stage, taken
    # verbatim from live run output.
    stdout = (
        "0 absent album(s), 19 partial album(s) -> 52 track(s) to fetch\n"
        "-> mislabel_redownload_pending.json: 3 track(s) queued for re-download\n"
        "bad files to delete: 2   (no device match: 0)\n"
        "split album groups: 381\n"
        "deluxe/base folder groups to merge: 7\n"
        "favorited/playlisted upgrade pairs: 4\n"
        "DRY-RUN: folders_touched=10 hard_deleted_dupes=1 tag_fixed=5 renumbered=6 "
        "slot_blocked=0 no_tracklist=0 unmatched_left_alone=0\n"
    )
    assert so.SpiralOrchestrator._actionable_count(stdout) == 52 + 3 + 2 + 381 + 7 + 4 + 1 + 5 + 6


def test_actionable_count_zero_on_clean_output():
    stdout = (
        "0 absent album(s), 0 partial album(s) -> 0 track(s) to fetch\n"
        "pending: 0\n"
        "bad files to delete: 0   (no device match: 0)\n"
        "split album groups: 0\n"
    )
    assert so.SpiralOrchestrator._actionable_count(stdout) == 0


def test_actionable_count_ignores_unrelated_text():
    # artist-completeness-report / favsync / covers / year_backfill don't
    # print any of the known patterns -- they ride along with the loop
    # (per user direction "everything loops") but never drive it.
    stdout = "255 followed artist(s) with any engagement signal -- checking top 12\n"
    assert so.SpiralOrchestrator._actionable_count(stdout) == 0
