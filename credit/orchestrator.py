"""
Credit Orchestrator - Coordinates the full credit-decisioning pipeline.

Flow: load user -> derive features (point-in-time) -> risk score -> policy rules
      -> persist (versioned + snapshot) -> notify -> return.
"""
from typing import Dict, Optional
from datetime import datetime
import json
import logging

from sqlalchemy import select

from credit.database import SessionLocal, now_naive
from credit.models import User, DecisionLog, LocationEvent
from credit.feature_engine import compute_features
from credit.risk_engine import heuristic_risk_score
from credit.rule_engine import evaluate_credit_decision
from credit.notifier import send_decision_email

logger = logging.getLogger(__name__)


async def process_credit_decision(
    customer_id: str,
    merchant_type: Optional[str] = None,
    inside_geofence: bool = False,
    as_of: Optional[datetime] = None,
) -> Optional[Dict]:
    """
    Run the credit-decisioning pipeline for a known customer.

    KPIs are derived server-side from the customer's transaction history — the
    client supplies only the customer id and the current location context.

    Returns None if the customer does not exist (caller maps this to 404).
    """
    logger.info("=" * 60)
    logger.info("CREDIT PIPELINE: process_credit_decision()")
    logger.info(f"Input - customer={customer_id}, merchant={merchant_type}, inside={inside_geofence}")

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.customer_id == customer_id))
        if user is None:
            logger.warning(f"✗ Unknown customer_id: {customer_id}")
            return None

        # Step 1: derive features (point-in-time)
        features = compute_features(session, customer_id, as_of=as_of)

        # Step 2: risk score (transparent heuristic; ML drops in here later)
        risk = heuristic_risk_score(features)

        # Step 3: explainable policy
        evaluation = evaluate_credit_decision(features, risk, merchant_type, inside_geofence)
        decision = evaluation["decision"]
        reasoning = evaluation["reasoning"]
        kpis = evaluation["kpis"]

        # Step 4: record the current visit (so location history grows naturally)
        if inside_geofence and merchant_type:
            session.add(LocationEvent(
                customer_id=customer_id, ts=now_naive(),
                lat=0.0, lon=0.0, dwell_seconds=0,
                matched_poi_type=merchant_type, matched_poi_name="(live evaluate)",
            ))

        # Step 5: persist the decision (versioned + point-in-time feature snapshot)
        try:
            session.add(DecisionLog(
                customer_id=customer_id,
                merchant_type=merchant_type,
                inside_geofence=inside_geofence,
                utilization=kpis["utilization"],
                credit_score=kpis["credit_score"],
                action=decision["action"],
                current_limit=decision["current_limit"],
                recommended_limit=decision["recommended_limit"],
                change_pct=decision["change_pct"],
                ruleset_version=decision["ruleset_version"],
                risk_score=risk["risk_score"],
                risk_band=risk["risk_band"],
                features_json=json.dumps(features),
                arm="champion",
            ))
            session.commit()
            logger.info("✓ Decision persisted to decision_logs")
        except Exception as e:
            logger.error(f"✗ Failed to persist decision: {e}", exc_info=True)
            session.rollback()

        customer_name = user.name
        to_email = user.email

    # Step 6: send (or simulate) the notification email
    full_decision = {"decision": decision, "reasoning": reasoning}
    email = send_decision_email(to_email, customer_name, full_decision)

    # Step 7: assemble result
    action = decision["action"]
    if action == "increase":
        message = f"Recommended a {decision['change_pct']:+.0f}% credit limit increase."
    elif action == "decrease":
        message = f"Recommended a {abs(decision['change_pct']):.0f}% credit limit reduction."
    else:
        message = "No credit limit change recommended."

    result = {
        "customer_id": customer_id,
        "customer_name": customer_name,
        "currency": "INR",
        "kpis": kpis,
        "features": features,
        "risk": risk,
        "decision": decision,
        "reasoning": reasoning,
        "email": email,
        "message": message,
    }

    logger.info(f"✓ Credit pipeline complete: {message}")
    logger.info("=" * 60)
    return result
