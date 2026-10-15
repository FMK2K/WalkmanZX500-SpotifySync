import spiral_orchestrator as so


def test_audit_mode_now_covers_dupes_mislabels_completeness_and_order():
    # 2026-10-13: "audit" used to be {tag, audit, covers, year_backfill}
    # only -- confirmed via live dry-run that it never looked at
    # duplicates, mislabeled tracks, incomplete albums/playlists, or
    # out-of-order track tags. Extended to cover all four (minus
    # storage_rebalance, a capacity concern not a quality one).
    audit = so._STAGE_MATRIX["audit"]

    # still does the original genre/cover/year job
    assert {"tag", "audit", "covers", "year_backfill"} <= audit

    # dupes, incl. cross-format (dedup_soft) + favorited/playlisted dupes
    assert "dedup_soft" in audit
    assert "fav_upgrade" in audit

    # mislabeled tracks (wrong song under right-looking tags)
    assert "duration_verify" in audit
    assert "mislabel_fix" in audit

    # incomplete albums + splintered/edition folders that hide completeness
    assert "catalog_scoped" in audit
    assert "desplinter" in audit
    assert "deluxe_merge" in audit

    # out-of-order tracks (TRCK tag rewrite) + playlist sync
    assert "album_normalize" in audit
    assert "favsync" in audit

    # storage_rebalance is a capacity concern, deliberately excluded
    assert "storage_rebalance" not in audit


def test_audit_mode_stage_set_is_curate_plus_tag_audit_minus_storage_rebalance():
    curate = so._STAGE_MATRIX["curate"]
    audit = so._STAGE_MATRIX["audit"]
    assert audit == (curate | {"tag", "audit", "covers", "year_backfill"}) - {"storage_rebalance"}


def test_other_modes_unchanged_by_the_audit_extension():
    assert so._STAGE_MATRIX["download"] == frozenset(
        {"completeness", "download", "transfer", "tag", "covers", "year_backfill"})
    assert so._STAGE_MATRIX["reorganize"] == frozenset(
        {"dedup_soft", "reorganize", "audit", "covers", "year_backfill", "storage_rebalance"})
