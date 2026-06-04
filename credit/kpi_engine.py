"""
KPI Engine - Computes the simplified credit KPIs used for decisioning
"""
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)

# Merchant category risk by POI type (POI discovery yields hotel/airport/mall)
MERCHANT_RISK_MAP = {
    "mall": "High",
    "airport": "High",
    "hotel": "Medium-High",
    "cafe": "Medium",
}


def compute_utilization(current_spend: float, current_limit: float) -> float:
    """
    Credit utilization ratio as a percentage.

    A non-positive limit is treated as fully utilized (100%) — a high-risk
    signal — rather than dividing by zero.
    """
    if current_limit <= 0:
        return 100.0
    return round((current_spend / current_limit) * 100, 1)


def utilization_band(utilization_pct: float) -> str:
    """< 40% low, 40-70% medium, > 70% high."""
    if utilization_pct < 40:
        return "low"
    if utilization_pct <= 70:
        return "medium"
    return "high"


def credit_score_band(score: int) -> str:
    """750+ excellent, 700-749 good, 650-699 moderate, < 650 risky."""
    if score >= 750:
        return "excellent"
    if score >= 700:
        return "good"
    if score >= 650:
        return "moderate"
    return "risky"


def merchant_risk(merchant_type: Optional[str]) -> str:
    """Map a POI/merchant type to its spend-probability risk band."""
    if not merchant_type:
        return "None"
    return MERCHANT_RISK_MAP.get(merchant_type.lower(), "None")


def compute_kpis(
    current_spend: float,
    current_limit: float,
    credit_score: int,
    merchant_type: Optional[str],
    inside_geofence: bool,
) -> Dict:
    """Assemble all KPIs into a single dictionary."""
    utilization = compute_utilization(current_spend, current_limit)
    kpis = {
        "utilization": utilization,
        "utilization_band": utilization_band(utilization),
        "credit_score": credit_score,
        "score_band": credit_score_band(credit_score),
        "merchant_type": merchant_type,
        "merchant_risk": merchant_risk(merchant_type),
        "inside_geofence": inside_geofence,
    }
    logger.info(f"  ✓ KPIs computed: {kpis}")
    return kpis
