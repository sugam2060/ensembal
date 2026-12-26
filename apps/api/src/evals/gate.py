"""May this version be published? The rules of handoff 3.9, as plain code."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Gate:
    min_cases: int
    min_pass_rate: float
    max_drop: float  # below the published version's rate on the same test set


def shared_rates[Key](
    published: Mapping[Key, bool], now: Mapping[Key, bool]
) -> tuple[float, float] | None:
    """(published, now) pass rates over the cases both answered; None if they share none."""
    shared = published.keys() & now.keys()
    if not shared:
        return None
    return (
        sum(published[k] for k in shared) / len(shared),
        sum(now[k] for k in shared) / len(shared),
    )


def failures(
    gate: Gate,
    results: Sequence[tuple[bool, bool]],
    compared: tuple[float, float] | None = None,
) -> list[str]:
    """Why it may not; empty when it may. Each result is (passed, critical).

    `compared` is what `shared_rates` found against the published version.
    """
    reasons = []
    if len(results) < gate.min_cases:
        reasons.append(f"needs {gate.min_cases} approved cases, ran {len(results)}")
    critical = sum(1 for passed, must in results if must and not passed)
    if critical:
        reasons.append(f"{critical} must-pass cases failed")
    rate = sum(passed for passed, _ in results) / len(results) if results else 0.0
    if rate < gate.min_pass_rate:
        reasons.append(f"pass rate {rate:.0%} is under {gate.min_pass_rate:.0%}")
    # A hair of slack: 0.90 - 0.85 is not exactly 0.05 in floating point.
    if compared is not None and compared[0] - compared[1] > gate.max_drop + 1e-9:
        was, now = compared
        reasons.append(f"pass rate fell from {was:.0%} to {now:.0%} on the same questions")
    return reasons
