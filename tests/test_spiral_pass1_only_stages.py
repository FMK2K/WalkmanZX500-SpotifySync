"""2026-10-15: duration_verify + mislabel_fix run on pass 1 only (a resumed
sweep on pass 2+ would re-flag pass 1's fresh replacements -- see
spiral_orchestrator's pass loop)."""
import sys
import types

import spiral_orchestrator as so


def test_duration_and_mislabel_run_on_pass_1_only(monkeypatch):
    calls = []

    def fake_run_tool(self, label, script, extra=None, **kw):
        calls.append((label, script))
        # keep the loop going all 3 passes (execute stops on a 0 pass)
        return {"returncode": 0, "stdout": "split album groups: 1\n"}

    monkeypatch.setattr(so.SpiralOrchestrator, "_run_tool", fake_run_tool)
    monkeypatch.setattr(so.SpiralOrchestrator, "_canary", lambda self: (True, {}))
    monkeypatch.setattr(so.SpiralOrchestrator, "_internal_manifest", lambda *a, **k: None)
    monkeypatch.setattr(so.SpiralOrchestrator, "_build_graph", lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "cohort_classifier",
                        types.SimpleNamespace(classify=lambda *a, **k: {}))

    orch = so.SpiralOrchestrator(mode="audit", dry_run=False)
    orch._stages = frozenset({"duration_verify", "mislabel_fix", "desplinter"})
    orch.run()

    scripts = [s for _l, s in calls]
    assert scripts.count("duration_verify.py") == 1             # sweep, pass 1
    assert scripts.count("duration_verify_categorize.py") == 1
    assert scripts.count("mislabel_redownload.py") == 1
    assert scripts.count("walkman_desplinter.py") == 3          # still loops
