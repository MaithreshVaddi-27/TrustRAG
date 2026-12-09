"""Unit tests for Gate 4/5 evaluation statistics and selective-risk helpers."""

from __future__ import annotations

import pytest

from tests.eval import statistics


def test_selective_abstention_rates_hand_computed():
    # 2 unanswerable (1 abstained, 1 answered) -> TPR=0.5
    # 2 answerable (2 answered, 0 abstained) -> FPR=0.0, coverage=1.0
    out = statistics.selective_abstention_rates(
        expected_unanswerable=[True, True, False, False],
        abstained=[True, False, False, False],
    )
    assert out["unanswerable_abstention_tpr"] == 0.5
    assert out["false_abstention_fpr"] == 0.0
    assert out["answerable_coverage"] == 1.0


def test_accuracy_rejection_curve_and_auarc():
    curve = statistics.accuracy_rejection_curve(
        confidences=[0.9, 0.7, 0.4, 0.2],
        correct=[True, True, False, False],
        abstained=[False, False, False, True],
    )
    assert curve["max_coverage"] == pytest.approx(0.75)
    assert curve["auarc"] > 0.85
    assert len(curve["points"]) == 3


def test_mcnemar_exact_binomial_and_chi2_branches():
    small = statistics.mcnemar_test(
        [True] * 10 + [False],
        [False] * 10 + [True],
    )
    assert small["method"] == "exact_binomial"
    assert small["discordant"] == 11
    assert small["p_value"] == pytest.approx(2 * (1 + 11) / (2**11))

    large = statistics.mcnemar_test(
        [True] * 25 + [False] * 5,
        [False] * 25 + [True] * 5,
    )
    assert large["method"] == "chi2_corrected"
    assert large["discordant"] == 30
    assert large["p_value"] < 0.01


def test_paired_bootstrap_reproducible_and_significant():
    a = [1.0, 0.9, 0.95, 0.85, 0.92, 0.88]
    b = [0.4, 0.5, 0.45, 0.35, 0.42, 0.48]
    res1 = statistics.paired_bootstrap_test(a, b, n_resamples=1000, seed=42)
    res2 = statistics.paired_bootstrap_test(a, b, n_resamples=1000, seed=42)
    assert res1 == res2
    assert res1["ci_low"] > 0.0
    assert res1["p_value"] < 0.01


def test_holm_bonferroni_adjustment_order():
    res = statistics.holm_bonferroni([0.04, 0.005, 0.03], alpha=0.05)
    assert [round(r["adjusted_p"], 4) for r in res] == [0.06, 0.015, 0.06]
    assert [r["reject"] for r in res] == [False, True, False]


def test_cohens_and_fleiss_kappa():
    assert statistics.cohens_kappa(["A", "B", "A", "B"], ["A", "B", "A", "B"]) == pytest.approx(1.0)
    # Two items rated by 3 annotators into 2 categories with unanimous agreement -> 1.0
    assert statistics.fleiss_kappa([[3, 0], [0, 3]]) == pytest.approx(1.0)
    # 50/50 split on every item -> 0 or negative kappa
    assert statistics.fleiss_kappa([[2, 2], [2, 2]]) <= 0.0
