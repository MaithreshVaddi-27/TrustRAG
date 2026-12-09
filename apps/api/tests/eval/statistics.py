"""
TRUSTRAG Gate 4/5 evaluation metrics — selective risk, IAA, and statistical tests.

Dependency-free (stdlib only) so the same functions run in CI and inside
offline evaluation scripts with deterministic outputs.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from typing import Any


def _validate_same_length(*sequences: list[Any]) -> int:
    lengths = {len(seq) for seq in sequences}
    if len(lengths) > 1:
        raise ValueError(f"Expected equal-length sequences, got lengths {sorted(lengths)}")
    return len(sequences[0]) if sequences else 0


def selective_abstention_rates(
    expected_unanswerable: list[bool],
    abstained: list[bool],
) -> dict[str, Any]:
    """Compute Gate 5 abstention TPR/FPR and answerable coverage from binary flags."""
    n = _validate_same_length(expected_unanswerable, abstained)
    tp = fp = tn = fn = 0
    for unans, abst in zip(expected_unanswerable, abstained, strict=True):
        if unans and abst:
            tp += 1
        elif not unans and abst:
            fp += 1
        elif not unans and not abst:
            tn += 1
        else:
            fn += 1

    total_unanswerable = tp + fn
    total_answerable = tn + fp
    return {
        "n": n,
        "tp_unanswerable_abstained": tp,
        "fn_unanswerable_answered": fn,
        "tn_answerable_answered": tn,
        "fp_answerable_abstained": fp,
        "unanswerable_abstention_tpr": tp / total_unanswerable if total_unanswerable else None,
        "false_abstention_fpr": fp / total_answerable if total_answerable else None,
        "answerable_coverage": tn / total_answerable if total_answerable else None,
    }


def accuracy_rejection_curve(
    confidences: list[float],
    correct: list[bool],
    abstained: list[bool] | None = None,
) -> dict[str, Any]:
    """Compute Coverage vs Accuracy points and trapezoidal AUARC.

    Items with ``abstained=True`` are rejected first before threshold sweeps over
    non-abstained items sorted descending by confidence.
    """
    n = _validate_same_length(confidences, correct)
    if abstained is not None:
        _validate_same_length(confidences, abstained)
    if n == 0:
        return {"n": 0, "auarc": 0.0, "points": []}

    active_indices = [
        i for i in range(n) if abstained is None or not abstained[i]
    ]
    ranked = sorted(active_indices, key=lambda idx: confidences[idx], reverse=True)
    if not ranked:
        return {"n": n, "auarc": 0.0, "points": []}

    # Group ties together so threshold sweeping cannot invent an ordering among identical scores.
    points: list[dict[str, float | int]] = []
    accepted = 0
    cum_correct = 0
    idx = 0
    while idx < len(ranked):
        score = float(confidences[ranked[idx]])
        while idx < len(ranked) and float(confidences[ranked[idx]]) == score:
            accepted += 1
            if correct[ranked[idx]]:
                cum_correct += 1
            idx += 1
        points.append(
            {
                "threshold": score,
                "accepted": accepted,
                "coverage": accepted / n,
                "accuracy": cum_correct / accepted,
            }
        )

    # Anchor area at (0.0, first accuracy) so step starts at zero coverage cleanly.
    auarc = points[0]["coverage"] * points[0]["accuracy"]
    for i in range(1, len(points)):
        prev_p, cur_p = points[i - 1], points[i]
        width = cur_p["coverage"] - prev_p["coverage"]
        auarc += width * (prev_p["accuracy"] + cur_p["accuracy"]) / 2.0

    max_cov = points[-1]["coverage"]
    return {
        "n": n,
        "auarc": auarc / max_cov if max_cov > 0 else 0.0,
        "raw_auarc": auarc,
        "max_coverage": max_cov,
        "points": points,
    }


def mcnemar_test(a_correct: list[bool], b_correct: list[bool]) -> dict[str, Any]:
    """Two-sided paired McNemar test (exact binomial when b+c < 25, else chi2)."""
    n = _validate_same_length(a_correct, b_correct)
    b = sum(1 for a, bb in zip(a_correct, b_correct, strict=True) if a and not bb)
    c = sum(1 for a, bb in zip(a_correct, b_correct, strict=True) if not a and bb)
    discordant = b + c

    if discordant == 0:
        return {
            "n": n,
            "a_only_correct": b,
            "b_only_correct": c,
            "discordant": 0,
            "method": "exact_binomial",
            "statistic": 0.0,
            "p_value": 1.0,
        }

    if discordant < 25:
        k_min = min(b, c)
        tail = sum(math.comb(discordant, k) for k in range(k_min + 1)) / (2**discordant)
        p_val = min(1.0, 2.0 * tail)
        return {
            "n": n,
            "a_only_correct": b,
            "b_only_correct": c,
            "discordant": discordant,
            "method": "exact_binomial",
            "statistic": float(k_min),
            "p_value": p_val,
        }

    chi2 = ((abs(b - c) - 1.0) ** 2) / discordant
    # For df=1 chi-square, P(X >= x) = erfc(sqrt(x / 2)).
    p_val = min(1.0, math.erfc(math.sqrt(chi2 / 2.0)))
    return {
        "n": n,
        "a_only_correct": b,
        "b_only_correct": c,
        "discordant": discordant,
        "method": "chi2_corrected",
        "statistic": chi2,
        "p_value": p_val,
    }


def paired_bootstrap_test(
    a_scores: list[float],
    b_scores: list[float],
    *,
    n_resamples: int = 10_000,
    seed: int = 0,
    ci: float = 0.95,
) -> dict[str, Any]:
    """Paired bootstrap test on ``mean(a_scores) - mean(b_scores)``."""
    n = _validate_same_length(a_scores, b_scores)
    if n == 0:
        raise ValueError("Cannot bootstrap empty score lists")
    if n_resamples <= 0:
        raise ValueError("n_resamples must be positive")
    if not (0.0 < ci < 1.0):
        raise ValueError("ci must lie in (0, 1)")

    diffs = [float(a) - float(b) for a, b in zip(a_scores, b_scores, strict=True)]
    observed_diff = sum(diffs) / n
    rng = random.Random(seed)

    boot_means: list[float] = []
    for _ in range(n_resamples):
        sample_sum = sum(diffs[rng.randrange(n)] for _ in range(n))
        boot_means.append(sample_sum / n)
    boot_means.sort()

    alpha = 1.0 - ci
    low_idx = max(0, min(n_resamples - 1, math.floor((alpha / 2.0) * (n_resamples - 1))))
    high_idx = max(0, min(n_resamples - 1, math.ceil((1.0 - alpha / 2.0) * (n_resamples - 1))))

    ge_zero = sum(1 for m in boot_means if m >= 0.0) / n_resamples
    le_zero = sum(1 for m in boot_means if m <= 0.0) / n_resamples
    p_val = min(1.0, 2.0 * min(ge_zero, le_zero))

    return {
        "n": n,
        "n_resamples": n_resamples,
        "seed": seed,
        "mean_diff": observed_diff,
        "ci_level": ci,
        "ci_low": boot_means[low_idx],
        "ci_high": boot_means[high_idx],
        "p_value": p_val,
    }


def holm_bonferroni(p_values: list[float], *, alpha: float = 0.05) -> list[dict[str, Any]]:
    """Apply step-down Holm-Bonferroni correction across a family of p-values."""
    m = len(p_values)
    if m == 0:
        return []
    for p in p_values:
        if not (0.0 <= p <= 1.0):
            raise ValueError(f"p-value out of range [0, 1]: {p}")

    order = sorted(range(m), key=lambda idx: p_values[idx])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, orig_idx in enumerate(order):
        scaled = min(1.0, p_values[orig_idx] * (m - rank))
        running_max = max(running_max, scaled)
        adjusted[orig_idx] = running_max

    return [
        {
            "index": i,
            "raw_p": float(p_values[i]),
            "adjusted_p": adjusted[i],
            "reject": adjusted[i] < alpha,
        }
        for i in range(m)
    ]


def cohens_kappa(rater_a: list[Any], rater_b: list[Any]) -> float:
    """Compute unweighted Cohen's kappa for two raters over identical items."""
    n = _validate_same_length(rater_a, rater_b)
    if n == 0:
        raise ValueError("Cannot compute kappa on empty annotations")

    po = sum(1 for a, b in zip(rater_a, rater_b, strict=True) if a == b) / n
    counts_a = Counter(rater_a)
    counts_b = Counter(rater_b)
    labels = set(counts_a) | set(counts_b)
    pe = sum((counts_a[lbl] / n) * (counts_b[lbl] / n) for lbl in labels)
    if pe >= 1.0:
        return 1.0 if po >= 1.0 else 0.0
    return (po - pe) / (1.0 - pe)


def fleiss_kappa(counts_matrix: list[list[int]]) -> float:
    """Compute Fleiss' kappa from an N x K matrix of category assignment counts."""
    if not counts_matrix:
        raise ValueError("Cannot compute Fleiss' kappa on empty matrix")
    n_raters = sum(counts_matrix[0])
    if n_raters <= 1:
        raise ValueError("Each item must have at least 2 ratings")
    k_categories = len(counts_matrix[0])
    if k_categories == 0:
        raise ValueError("Must have at least one category")
    for row in counts_matrix:
        if len(row) != k_categories or sum(row) != n_raters:
            raise ValueError("All rows must share the same category count and total rater count")

    n_items = len(counts_matrix)
    p_j = [
        sum(row[j] for row in counts_matrix) / (n_items * n_raters) for j in range(k_categories)
    ]
    pe = sum(p * p for p in p_j)

    p_i = [
        (sum(c * c for c in row) - n_raters) / (n_raters * (n_raters - 1)) for row in counts_matrix
    ]
    po = sum(p_i) / n_items
    if pe >= 1.0:
        return 1.0 if po >= 1.0 else 0.0
    return (po - pe) / (1.0 - pe)
