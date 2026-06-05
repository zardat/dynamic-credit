"""
Feature Engine - Derives credit KPIs/features server-side from a user's
transaction and location history.

Point-in-time correct: only records with ts <= as_of are considered, so the
same function can compute features for a live decision (as_of = now) or for a
historical decision when training a model later.
"""
from typing import Dict, Optional
from datetime import datetime, timedelta
import logging

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from credit.models import User, Transaction, LocationEvent
from credit.kpi_engine import compute_utilization, utilization_band, credit_score_band

logger = logging.getLogger(__name__)

HIGH_SPEND_CATEGORIES = {"mall", "airport", "hotel"}


def _sum(txns, kind: str) -> float:
    return sum(t.amount for t in txns if t.type == kind)


def compute_features(session: Session, customer_id: str,
                     as_of: Optional[datetime] = None) -> Optional[Dict]:
    """
    Compute the feature vector for a user as of a point in time.

    Returns None if the user does not exist.
    """
    from credit.database import now_naive
    if as_of is None:
        as_of = now_naive()

    user = session.scalar(select(User).where(User.customer_id == customer_id))
    if user is None:
        logger.warning(f"compute_features: unknown customer_id {customer_id}")
        return None

    # Point-in-time slice of this user's transactions
    txns = list(session.scalars(
        select(Transaction).where(
            Transaction.customer_id == customer_id,
            Transaction.ts <= as_of,
        )
    ))

    purchases_all = _sum(txns, "purchase")
    payments_all = _sum(txns, "payment")

    # Standing balance / utilization (clamped ≥ 0)
    balance = max(0.0, purchases_all - payments_all)
    utilization = compute_utilization(balance, user.credit_limit)

    # Windowed spend (purchases only)
    d7, d30, d60, d90 = (as_of - timedelta(days=n) for n in (7, 30, 60, 90))
    spend_7d = sum(t.amount for t in txns if t.type == "purchase" and t.ts > d7)
    spend_30d = sum(t.amount for t in txns if t.type == "purchase" and t.ts > d30)
    spend_prev_30d = sum(t.amount for t in txns
                         if t.type == "purchase" and d60 < t.ts <= d30)

    # Trend: ratio of this 30d vs prior 30d (1.0 = flat)
    spend_trend = round(spend_30d / spend_prev_30d, 2) if spend_prev_30d > 0 else None

    # 90-day behavioural ratios
    txns_90 = [t for t in txns if t.ts > d90]
    purchases_90 = _sum(txns_90, "purchase")
    payments_90 = _sum(txns_90, "payment")
    high_spend_90 = sum(t.amount for t in txns_90
                        if t.type == "purchase" and t.merchant_category in HIGH_SPEND_CATEGORIES)
    high_spend_ratio = round(high_spend_90 / purchases_90, 2) if purchases_90 > 0 else 0.0
    repayment_ratio = round(payments_90 / purchases_90, 2) if purchases_90 > 0 else 0.0

    # Tenure
    months_on_book = round((as_of - user.account_open_date).days / 30.0, 1)

    # Hotspot visit frequency (last 30 days, high-spend POIs)
    hotspot_visits_30d = session.scalar(
        select(func.count()).select_from(LocationEvent).where(
            LocationEvent.customer_id == customer_id,
            LocationEvent.ts <= as_of,
            LocationEvent.ts > d30,
            LocationEvent.matched_poi_type.in_(tuple(HIGH_SPEND_CATEGORIES)),
        )
    ) or 0

    features = {
        # exogenous inputs
        "credit_score": user.credit_score,
        "score_band": credit_score_band(user.credit_score),
        "annual_income": user.annual_income,
        "credit_limit": user.credit_limit,
        # derived behavioural features
        "balance": round(balance, 2),
        "utilization": utilization,
        "utilization_band": utilization_band(utilization),
        "spend_7d": round(spend_7d, 2),
        "spend_30d": round(spend_30d, 2),
        "spend_prev_30d": round(spend_prev_30d, 2),
        "spend_trend": spend_trend,
        "high_spend_ratio": high_spend_ratio,
        "repayment_ratio": repayment_ratio,
        "months_on_book": months_on_book,
        "hotspot_visits_30d": int(hotspot_visits_30d),
        "as_of": as_of.isoformat(),
    }
    logger.info(f"  ✓ Features for {customer_id}: util={utilization}%, "
                f"repay={repayment_ratio}, visits={hotspot_visits_30d}, trend={spend_trend}")
    return features
