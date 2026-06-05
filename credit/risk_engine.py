"""
Risk Engine - Produces a probability-of-default-like risk score from features.

This is a TRANSPARENT heuristic so the demo is fully explainable. It is also the
seam for machine learning: Phase 3 replaces the body of `heuristic_risk_score`
with `model.predict_proba(features)` + SHAP reason codes, keeping the exact same
return contract: {risk_score, risk_band, reason_codes}.
"""
from typing import Dict
import logging

logger = logging.getLogger(__name__)

# Risk band thresholds on the 0..1 score (higher = riskier)
LOW_MAX = 0.33
HIGH_MIN = 0.66


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def heuristic_risk_score(features: Dict) -> Dict:
    """
    Blend a handful of features into a 0..1 risk score with reason codes.

    Weights are intentionally simple and documented so the output is auditable.
    """
    score = features.get("credit_score", 700)
    utilization = features.get("utilization", 0.0)          # percent
    repayment_ratio = features.get("repayment_ratio", 0.0)  # payments/purchases (90d)
    months_on_book = features.get("months_on_book", 0.0)
    spend_trend = features.get("spend_trend")               # 30d / prev-30d, or None

    contributions = []  # (label, delta) — positive delta increases risk

    # 1) Bureau score (strongest signal). Map 600..800 → 0.6..0.0 risk.
    score_risk = _clamp01((800 - score) / 200.0)
    contributions.append((f"Credit score {score}", round(0.45 * score_risk, 3)))

    # 2) Utilization. 0%→0 risk, 100%→max. Slightly convex (high util hurts more).
    util_risk = _clamp01(utilization / 100.0) ** 1.3
    contributions.append((f"Utilization {utilization}%", round(0.35 * util_risk, 3)))

    # 3) Repayment behaviour. Good repayers (ratio→1) reduce risk.
    repay_risk = _clamp01(1.0 - repayment_ratio)
    contributions.append((f"Repayment ratio {repayment_ratio}", round(0.10 * repay_risk, 3)))

    # 4) Thin file. < 12 months on book adds a little risk.
    tenure_risk = _clamp01((12 - months_on_book) / 12.0)
    contributions.append((f"{months_on_book} months on book", round(0.05 * tenure_risk, 3)))

    # 5) Spending acceleration. A sharp recent spike adds a little risk.
    if spend_trend is not None and spend_trend > 1.5:
        trend_risk = _clamp01((spend_trend - 1.5) / 2.0)
        contributions.append((f"Spend accelerating (x{spend_trend})", round(0.05 * trend_risk, 3)))

    risk_score = round(_clamp01(sum(delta for _, delta in contributions)), 3)
    risk_band = "low" if risk_score < LOW_MAX else ("high" if risk_score >= HIGH_MIN else "medium")

    # Reason codes: the largest positive contributors, most important first
    drivers = sorted([c for c in contributions if c[1] > 0], key=lambda c: -c[1])
    reason_codes = [f"{label} (+{delta})" for label, delta in drivers[:4]]

    logger.info(f"  ✓ Risk score {risk_score} ({risk_band}); drivers={reason_codes}")
    return {
        "risk_score": risk_score,
        "risk_band": risk_band,
        "reason_codes": reason_codes,
        "model": "heuristic-v1",
    }
