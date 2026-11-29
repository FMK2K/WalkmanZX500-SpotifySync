"""
mk34_invariants.py — the InvariantViolation exception raised by the observation halt gate
(mk15_halt_gate, mk37_wiring.enforce_observation_halt). A hard stop, not a log line.
"""

from __future__ import annotations

from typing import Optional


class InvariantViolation(RuntimeError):
    """Raised when a hard invariant is violated. Must not be caught and swallowed."""

    def __init__(self, invariant_name: str, detail: str,
                 sample: Optional[list] = None):
        self.invariant_name = invariant_name
        self.detail = detail
        self.sample = sample or []
        sample_str = (f" Sample (first 3): {sample[:3]!r}" if sample else "")
        super().__init__(
            f"INVARIANT_VIOLATED [{invariant_name}]: {detail}{sample_str}"
        )
