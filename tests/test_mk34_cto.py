"""
test_mk34_cto.py — what survives of the MK34 suite after the dead MK34 modules were removed (2026-11-29):
the Class B state-divergence check and the MK28-MK33 continuity markers.
"""

import os, sys

# Ensure local imports work whether run from project root or anywhere
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ─── helpers ────────────────────────────────────────────────────────────────

def _section(name):
    print(f"\n{'═' * 65}")
    print(f"  {name}")
    print('═' * 65)


_passed, _failed = 0, 0
def _ok(label):
    global _passed; _passed += 1
    print(f"  ✅ {label}")
def _fail(label, exc=None):
    global _failed; _failed += 1
    print(f"  🔴 {label}" + (f"  [{exc}]" if exc else ""))


def _check(label, cond, exc=None):
    if cond: _ok(label)
    else:    _fail(label, exc)


def test_failure_classes():
    _section("Class B: state divergence")
    from device_inventory import check_state_divergence
    _check("Class B: 27,901 vs 0 is detected as divergence",
           check_state_divergence(27901, 0) is True)
    _check("Class B: 27,901 vs 27,500 is within tolerance",
           check_state_divergence(27901, 27500) is False)


def test_mk33_continuity():
    _section("MK28-MK33 continuity")

    from genre_client import classify_conflict_severity, get_provider_budget_status
    from config import POLICY_VERSION, AUTHORITY_POLICY, freeze_policy_snapshot
    from sync_state import _PROCESS_OWNER_ID
    from ai_helper import validate_ai_genre_result
    metakey_src = open('meta_key.py').read()

    # MK33 markers
    _check("MK33 O1: POLICY_VERSION present",
           POLICY_VERSION.startswith("mk33"))
    _check("MK33 O1: freeze_policy_snapshot returns dict",
           isinstance(freeze_policy_snapshot(), dict))
    _check("MK33 O2: provider buckets initialized",
           isinstance(get_provider_budget_status(), dict))
    _check("MK33 O3: novel severity tier present",
           classify_conflict_severity("Amapiano", "HyperPop") == "novel")
    _check("MK33 O4: _PROCESS_OWNER_ID is UUID-shaped",
           len(str(_PROCESS_OWNER_ID)) == 36)

    # MK32 markers
    _check("MK32 N1: AUTHORITY_POLICY frozen via MappingProxyType",
           type(AUTHORITY_POLICY).__name__ == 'mappingproxy')
    _check("MK32 N3: classify_conflict_severity returns 4 tiers",
           {classify_conflict_severity("Classical", "Drill"),
            classify_conflict_severity("Neo Soul", "Alt R&B"),
            classify_conflict_severity("Amapiano", "HyperPop")}
            >= {"categorical", "taxonomic", "novel"})

    # MK30 markers
    r = validate_ai_genre_result({'genre': 'House', '_source': 'lastfm'})
    _check("MK30 F1: external sources have evaluability=verifiable",
           r['evaluability'] == 'verifiable')
    _check("MK30 F1: external sources have confidence=None",
           r['confidence'] is None)

    # MK28 markers
    _check("MK28 E2: _METAKEY_SCHEMA_VERSION is mk28",
           '_METAKEY_SCHEMA_VERSION = "mk28"' in metakey_src)

    # MK29 markers
    _check("MK29 G1: _source_type field added",
           '_source_type' in r)


if __name__ == "__main__":
    test_failure_classes()
    test_mk33_continuity()
    print(f"\n  MK34 survivors: {_passed}/{_passed+_failed} passed")
    sys.exit(0 if _failed == 0 else 1)
