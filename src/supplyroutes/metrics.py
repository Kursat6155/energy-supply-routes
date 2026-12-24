"""Metrics for comparing predicted changes with EIA observed changes.

All comparisons are changes: model(disrupted) - model(2024 baseline) against
EIA(2026 quarter) - EIA(mean of 2Q25, 3Q25, 4Q25). Missing EIA values stay
missing; a blank cell is never treated as zero.
"""

from __future__ import annotations

from typing import Iterable, Mapping, Sequence

import numpy as np

DEAD_BANDS = {"crude": 0.2, "lng": 0.3}


def baseline_mean(
    values: Sequence[float | None],
) -> float | None:
    """Mean of the available values; return None when all are missing."""
    present = [float(v) for v in values if v is not None]
    if not present:
        return None
    return sum(present) / len(present)


def observed_change(target: float | None, baseline_values: Sequence[float | None]) -> float | None:
    """Return target minus the mean of available baseline values.

    A blank target or an all-blank baseline gives None. Blank baseline cells
    are skipped, not filled with zero.
    """
    base = baseline_mean(baseline_values)
    if target is None or base is None:
        return None
    return float(target) - base


def dead_band(product: str) -> float:
    """Return the dead band in native units for one product."""
    if product not in DEAD_BANDS:
        raise ValueError(f"unknown product {product!r}")
    return DEAD_BANDS[product]


def sign_category(value: float | None, band: float) -> int | None:
    """Classify a change as -1, 0 (inside dead band) or +1."""
    if value is None:
        return None
    if value > band:
        return 1
    if value < -band:
        return -1
    return 0


def sign_hit(predicted: float | None, observed: float | None, band: float) -> bool | None:
    """True when predicted and observed fall in the same dead-band category.

    Both values inside the dead band count as a hit (unchanged versus
    unchanged); missing observed gives None.
    """
    p = sign_category(predicted, band)
    o = sign_category(observed, band)
    if p is None or o is None:
        return None
    return p == o


def errors_from_pairs(
    pairs: Iterable[tuple[float | None, float | None]]
) -> tuple[list[float], int]:
    """Return (predicted - observed) errors and missing-observation count."""
    errors: list[float] = []
    missing = 0
    for predicted, observed in pairs:
        if predicted is None or observed is None:
            missing += 1
            continue
        errors.append(float(predicted) - float(observed))
    return errors, missing


def mae(errors: Sequence[float]) -> float | None:
    """Mean absolute error; None for an empty sample."""
    if not errors:
        return None
    return float(np.mean(np.abs(np.asarray(errors, dtype=float))))


def ratio_to_baseline(model_mae: float | None, baseline_mae: float | None) -> float | None:
    """Ratio model MAE / baseline-model MAE; None when undefined."""
    if model_mae is None or baseline_mae is None:
        return None
    if baseline_mae == 0:
        return None
    return float(model_mae / baseline_mae)


def leave_one_out_mae_ratios(
    observations: Mapping[str, tuple[float | None, float]],
) -> list[dict]:
    """Leave-one-chokepoint-out MAE ratios.

    ``observations`` maps chokepoint -> (model_error_or_None, absolute_observed_change).
    The baseline model predicts zero change, so its MAE on any subset is the
    mean absolute observed change on that subset. Returns one row per left-out
    chokepoint with the remaining-sample ratio.
    """
    out: list[dict] = []
    chokepoints = sorted(observations)
    for dropped in chokepoints:
        kept = [observations[ch] for ch in chokepoints if ch != dropped]
        model_errors = [mod for mod, _obs in kept if mod is not None]
        obs_errors = [obs for mod, obs in kept if mod is not None]
        if not model_errors:
            continue
        model_mae = float(np.mean(np.abs(model_errors)))
        m0_mae = float(np.mean(obs_errors))
        out.append(
            {
                "left_out_chokepoint": dropped,
                "n_scored": len(model_errors),
                "mae_model": model_mae,
                "mae_m0": m0_mae,
                "ratio_to_m0": ratio_to_baseline(model_mae, m0_mae),
            }
        )
    return out
