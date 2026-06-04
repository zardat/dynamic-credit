"""
Rule Engine - Deterministic, explainable credit-limit decisioning

Risk control dominates location: an over-utilized or low-score profile is
restricted regardless of where the user is. A location-driven increase only
fires for a healthy profile inside a high-spend hotspot.
"""
from typing import Dict, Optional
import logging

from credit.kpi_engine import (
    compute_utilization,
    utilization_band,
    credit_score_band,
    merchant_risk,
)

logger = logging.getLogger(__name__)

# Decision magnitudes
INCREASE_PCT = 20.0
DECREASE_PCT = 25.0

# Risk thresholds
HIGH_UTILIZATION = 70.0
LOW_UTILIZATION = 40.0
SAFE_SCORE = 700
MIN_SCORE = 650


def _round_to_hundred(value: float) -> float:
    """Round a rupee figure to the nearest ₹100 for clean recommendations."""
    return float(round(value, -2))


def evaluate_credit_decision(
    credit_score: int,
    current_limit: float,
    current_spend: float,
    merchant_type: Optional[str],
    inside_geofence: bool,
) -> Dict:
    """
    Apply the rule-based campaign logic and return the decision + reasoning.

    Branches are evaluated top-down; the first match wins.
    """
    utilization = compute_utilization(current_spend, current_limit)
    util_band = utilization_band(utilization)
    score_band = credit_score_band(credit_score)
    m_risk = merchant_risk(merchant_type)

    logger.info(f"Function: evaluate_credit_decision()")
    logger.info(
        f"  utilization={utilization}% ({util_band}), score={credit_score} "
        f"({score_band}), merchant={merchant_type} ({m_risk}), inside={inside_geofence}"
    )

    reasoning = []

    # ── Branch 1: RESTRICT / DECREASE (risk control, location-independent) ──
    if utilization > HIGH_UTILIZATION or credit_score < MIN_SCORE:
        if utilization > HIGH_UTILIZATION:
            reasoning.append(
                f"High credit utilization ({utilization}%) signals elevated repayment risk."
            )
        if credit_score < MIN_SCORE:
            reasoning.append(
                f"Credit score ({credit_score}) is below the safe lending threshold of {MIN_SCORE}."
            )
        reasoning.append("Recommending a credit limit reduction to contain exposure.")
        signed_pct = -DECREASE_PCT
        action = "decrease"
        location_boost = False

    # ── Branch 2: INCREASE (healthy profile inside a high-spend hotspot) ──
    elif (
        utilization < LOW_UTILIZATION
        and credit_score >= SAFE_SCORE
        and inside_geofence
        and m_risk == "High"
    ):
        reasoning.append(
            f"Low credit utilization ({utilization}%) indicates healthy repayment capacity."
        )
        reasoning.append(f"Strong credit score ({credit_score}, {score_band}).")
        reasoning.append(
            f"Inside a high-spend hotspot ({merchant_type}) — location-driven enablement applied."
        )
        signed_pct = INCREASE_PCT
        action = "increase"
        location_boost = True

    # ── Branch 3: NO CHANGE ──
    else:
        if util_band == "medium":
            reasoning.append(
                f"Medium credit utilization ({utilization}%) — maintaining the current limit."
            )
        if not inside_geofence:
            reasoning.append(
                "Not inside a high-spend hotspot, so no location-driven increase is applied."
            )
        elif m_risk in ("Medium-High", "Medium"):
            reasoning.append(
                f"Merchant category ({merchant_type}) carries {m_risk.lower()} spend risk — no increase."
            )
        if credit_score < SAFE_SCORE and credit_score >= MIN_SCORE:
            reasoning.append(
                f"Credit score ({credit_score}, {score_band}) does not qualify for an increase."
            )
        if not reasoning:
            reasoning.append("Profile does not meet the criteria for a limit change.")
        signed_pct = 0.0
        action = "no_change"
        location_boost = False

    if action == "no_change":
        recommended_limit = float(current_limit)
    else:
        recommended_limit = _round_to_hundred(current_limit * (1 + signed_pct / 100))

    change_amount = round(recommended_limit - current_limit, 2)

    decision = {
        "action": action,
        "current_limit": float(current_limit),
        "recommended_limit": recommended_limit,
        "change_pct": signed_pct,
        "change_amount": change_amount,
        "location_boost_applied": location_boost,
    }

    logger.info(f"  ✓ Decision: {action} ({signed_pct:+}%) -> ₹{recommended_limit:,.0f}")

    return {
        "decision": decision,
        "reasoning": reasoning,
        "kpis": {
            "utilization": utilization,
            "utilization_band": util_band,
            "credit_score": credit_score,
            "score_band": score_band,
            "merchant_type": merchant_type,
            "merchant_risk": m_risk,
            "inside_geofence": inside_geofence,
        },
    }
