"""2026-10-17 GUI audit: state files read from src/ after the src/ reorg (cohorts
always empty -> LibraryAuditor never ran), instrumentals hard-deleted as dups of
the vocal track, and case-only desplinter collisions left as unknown size."""
import pathlib
import cohort_classifier as cc
import snapshot_cross_check as scc
import walkman_album_normalize as n

STATE = pathlib.Path(__file__).resolve().parent.parent / "state"


def test_state_files_resolve_to_state_dir():
    assert scc.SNAPSHOT.parent == STATE


def test_instrumental_does_not_match_vocal_track():
    canon = [(9, "Young Girl", n._fz("Young Girl")), (10, "Young Girl - Instrumental",
             n._fz("Young Girl - Instrumental"))]
    assert n._best_canon("Young Girl - Instrumental", "08", canon[:1]) == (None, None)
    assert n._best_canon("Young Girl - Instrumental", "08", canon) == (10, "Young Girl - Instrumental")
    assert n._best_canon("Young Girl", "09", canon) == (9, "Young Girl")
    assert n._best_canon("Live Forever", "01", [(1, "Live Forever", n._fz("Live Forever"))]) == (1, "Live Forever")
