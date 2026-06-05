"""
Rule Engine - Deterministic, explainable credit-limit policy.

This is the POLICY layer that sits on top of the risk score. Keeping it as
transparent rules (rather than letting a model decide the action directly)
preserves explainability/auditability — the risk model informs the decision,
it does not make it. Risk control dominates location: a high-risk or
over-utilized profile is restricted regardless of where the user is.
"""
from typing import Dict, Optional
import logging

from credit.kpi_engine import merchant_risk

logger = logging.getLogger(__name__)

RULESET_VERSION = "rules-v2-risk"

# Decision magnitudes
INCREASE_PCT = 20.0
DECREASE_PCT = 25.0

# Policy thresholds
HIGH_UTILIZATION = 70.0
LOW_UTILIZATION = 40.0
SAFE_SCORE = 700
MIN_SCORE = 650


def _round_to_hundred(value: float) -> float:
    """Round a rupee figure to the nearest ₹100 for clean recommendations."""
    return float(round(value, -2))


def evaluate_credit_decision(
    features: Dict,
    risk: Dict,
    merchant_type: Optional[str],
    inside_geofence: bool,
) -> Dict:
    """
    Apply the risk-aware policy and return the decision + reasoning.

    Args:
        features: output of feature_engine.compute_features()
        risk: output of risk_engine.heuristic_risk_score()
    Branches are evaluated top-down; the first match wins.
    """
    utilization = features["utilization"]
    util_band = features["utilization_band"]
    credit_score = features["credit_score"]
    score_band = features["score_band"]
    current_limit = features["credit_limit"]
    hotspot_visits = features.get("hotspot_visits_30d", 0)
    risk_band = risk["risk_band"]
    m_risk = merchant_risk(merchant_type)

    logger.info(f"Function: evaluate_credit_decision() [{RULESET_VERSION}]")
    logger.info(
        f"  risk={risk['risk_score']} ({risk_band}), utilization={utilization}% ({util_band}), "
        f"score={credit_score} ({score_band}), merchant={merchant_type} ({m_risk}), inside={inside_geofence}"
    )

    reasoning = []

    # ── Branch 1: RESTRICT / DECREASE (risk control, location-independent) ──
    if risk_band == "high" or utilization > HIGH_UTILIZATION or credit_score < MIN_SCORE:
        if risk_band == "high":
            reasoning.append(f"Risk model flags this profile as high risk (score {risk['risk_score']}).")
        if utilization > HIGH_UTILIZATION:
            reasoning.append(f"High credit utilization ({utilization}%) signals elevated repayment risk.")
        if credit_score < MIN_SCORE:
            reasoning.append(f"Credit score ({credit_score}) is below the safe lending threshold of {MIN_SCORE}.")
        reasoning.append("Recommending a credit limit reduction to contain exposure.")
        signed_pct = -DECREASE_PCT
        action = "decrease"
        location_boost = False

    # ── Branch 2: INCREASE (low risk + healthy + inside a high-spend hotspot) ──
    elif (
        risk_band == "low"
        and utilization < LOW_UTILIZATION
        and credit_score >= SAFE_SCORE
        and inside_geofence
        and m_risk == "High"
    ):
        reasoning.append(f"Risk model rates this profile low risk (score {risk['risk_score']}).")
        reasoning.append(f"Low credit utilization ({utilization}%) indicates healthy repayment capacity.")
        reasoning.append(f"Strong credit score ({credit_score}, {score_band}).")
        reasoning.append(f"Inside a high-spend hotspot ({merchant_type}) — location-driven enablement applied.")
        if hotspot_visits >= 3:
            reasoning.append(f"Frequent high-spend-hotspot visitor ({hotspot_visits} visits in 30 days) — supporting evidence.")
        signed_pct = INCREASE_PCT
        action = "increase"
        location_boost = True

    # ── Branch 3: NO CHANGE ──
    else:
        if risk_band == "medium":
            reasoning.append(f"Risk model rates this profile medium risk (score {risk['risk_score']}) — holding the limit.")
        if util_band == "medium":
            reasoning.append(f"Medium credit utilization ({utilization}%) — maintaining the current limit.")
        if not inside_geofence:
            reasoning.append("Not inside a high-spend hotspot, so no location-driven increase is applied.")
        elif m_risk in ("Medium-High", "Medium"):
            reasoning.append(f"Merchant category ({merchant_type}) carries {m_risk.lower()} spend risk — no increase.")
        if MIN_SCORE <= credit_score < SAFE_SCORE:
            reasoning.append(f"Credit score ({credit_score}, {score_band}) does not qualify for an increase.")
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
        "ruleset_version": RULESET_VERSION,
    }

    logger.info(f"  ✓ Decision: {action} ({signed_pct:+}%) -> ₹{recommended_limit:,.0f}")

    # KPIs surfaced to the UI (merchant context joined onto the derived features)
    kpis = {
        "utilization": utilization,
        "utilization_band": util_band,
        "credit_score": credit_score,
        "score_band": score_band,
        "merchant_type": merchant_type,
        "merchant_risk": m_risk,
        "inside_geofence": inside_geofence,
    }

    return {"decision": decision, "reasoning": reasoning, "kpis": kpis}
