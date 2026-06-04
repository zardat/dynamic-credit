"""
Credit Orchestrator - Coordinates the full credit-decisioning pipeline

Flow: compute KPIs -> apply rules -> persist decision -> send email -> return.
"""
from typing import Dict, Optional
import logging

from sqlalchemy import select

from credit.rule_engine import evaluate_credit_decision
from credit.notifier import send_decision_email
from credit.database import SessionLocal
from credit.models import DummyUser, DecisionLog

logger = logging.getLogger(__name__)


async def process_credit_decision(
    customer_id: str,
    credit_score: int,
    current_limit: float,
    current_spend: float,
    merchant_type: Optional[str],
    inside_geofence: bool,
) -> Dict:
    """
    Run the credit-decisioning pipeline and return a complete result dict.

    Persistence and email are best-effort: a failure in either still returns
    the recommendation to the caller.
    """
    logger.info("=" * 60)
    logger.info("CREDIT PIPELINE: process_credit_decision()")
    logger.info(
        f"Input - customer={customer_id}, score={credit_score}, limit={current_limit}, "
        f"spend={current_spend}, merchant={merchant_type}, inside={inside_geofence}"
    )

    # Step 1-2: Compute KPIs + apply rules
    evaluation = evaluate_credit_decision(
        credit_score=credit_score,
        current_limit=current_limit,
        current_spend=current_spend,
        merchant_type=merchant_type,
        inside_geofence=inside_geofence,
    )
    kpis = evaluation["kpis"]
    decision = evaluation["decision"]
    reasoning = evaluation["reasoning"]

    # Resolve the customer name/email (best-effort lookup)
    customer_name = customer_id
    to_email = None
    try:
        with SessionLocal() as session:
            user = session.scalar(
                select(DummyUser).where(DummyUser.customer_id == customer_id)
            )
            if user is None:
                # Fall back to the seeded user if the id doesn't match
                user = session.scalars(select(DummyUser)).first()
            if user is not None:
                customer_name = user.name
                to_email = user.email
    except Exception as e:
        logger.error(f"✗ User lookup failed: {e}", exc_info=True)

    if not to_email:
        to_email = "demo@geosmart.demo"

    # Step 3: Persist the decision (best-effort)
    try:
        with SessionLocal() as session:
            session.add(
                DecisionLog(
                    customer_id=customer_id,
                    merchant_type=merchant_type,
                    inside_geofence=inside_geofence,
                    utilization=kpis["utilization"],
                    credit_score=credit_score,
                    action=decision["action"],
                    current_limit=decision["current_limit"],
                    recommended_limit=decision["recommended_limit"],
                    change_pct=decision["change_pct"],
                )
            )
            session.commit()
        logger.info("✓ Decision persisted to decision_logs")
    except Exception as e:
        logger.error(f"✗ Failed to persist decision: {e}", exc_info=True)

    # Step 4: Send (or simulate) the notification email
    full_decision = {"decision": decision, "reasoning": reasoning}
    email = send_decision_email(to_email, customer_name, full_decision)

    # Step 5: Assemble result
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
        "decision": decision,
        "reasoning": reasoning,
        "email": email,
        "message": message,
    }

    logger.info(f"✓ Credit pipeline complete: {message}")
    logger.info("=" * 60)
    return result
