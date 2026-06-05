"""
Database setup - SQLite engine, session factory, table creation and seeding
"""
import os
import random
import logging
from pathlib import Path
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker

from credit.models import Base, User, Transaction, LocationEvent

logger = logging.getLogger(__name__)

# SQLite file lives at the repo root (one level above this package)
DB_PATH = Path(__file__).parent.parent / "geosmart.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

# Transaction categories
HIGH_SPEND = ["mall", "airport", "hotel"]
EVERYDAY = ["grocery", "fuel", "dining", "pharmacy"]


def now_naive() -> datetime:
    """Current UTC time as a naive datetime (consistent with stored timestamps)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Each profile is tuned to land in a specific decision branch.
DEMO_USERS = [
    {
        "customer_id": "CUST001", "name": "Aarav Sharma",
        "email": "aarav@example.com", "credit_score": 760, "annual_income": 1_800_000,
        "credit_limit": 150_000, "target_util": 0.27, "tenure_days": 820,
        "recent_spend": 52_000, "recent_payments": 44_000, "mall_heavy": True,
        "hotspot_visits": 9,   # frequent mall visitor → increase candidate
    },
    {
        "customer_id": "CUST002", "name": "Priya Nair", "email": "priya@example.com",
        "credit_score": 710, "annual_income": 1_500_000, "credit_limit": 200_000,
        "target_util": 0.55, "tenure_days": 510, "recent_spend": 30_000,
        "recent_payments": 16_000, "mall_heavy": False, "hotspot_visits": 2,  # → no change
    },
    {
        "customer_id": "CUST003", "name": "Rohan Mehta", "email": "rohan@example.com",
        "credit_score": 640, "annual_income": 700_000, "credit_limit": 120_000,
        "target_util": 0.45, "tenure_days": 300, "recent_spend": 18_000,
        "recent_payments": 8_000, "mall_heavy": False, "hotspot_visits": 1,  # low score → decrease
    },
    {
        "customer_id": "CUST004", "name": "Ishaan Gupta", "email": "ishaan@example.com",
        "credit_score": 780, "annual_income": 2_500_000, "credit_limit": 250_000,
        "target_util": 0.85, "tenure_days": 240, "recent_spend": 40_000,
        "recent_payments": 22_000, "mall_heavy": True, "hotspot_visits": 3,  # high util → decrease
    },
]


def init_db() -> None:
    """Create all tables if they do not already exist."""
    logger.info("=" * 60)
    logger.info("Initializing database")
    logger.info(f"Database URL: {DATABASE_URL}")
    Base.metadata.create_all(engine)
    logger.info(f"✓ Tables ensured: {list(Base.metadata.tables.keys())}")
    logger.info("=" * 60)


def _make_transactions(cfg: dict, now: datetime) -> list:
    """
    Build a static, deterministic transaction history for one user.

    Net balance lands ~exactly on target utilization: an anchor purchase carries
    the balance, while recent purchases are fully offset by recent payments so the
    running balance stays put but the last 7/30 days still show activity.
    """
    cid = cfg["customer_id"]
    balance = round(cfg["credit_limit"] * cfg["target_util"])
    txns = []

    # Anchor purchase ~75 days ago that carries the standing balance
    anchor_cat = "mall" if cfg["mall_heavy"] else "grocery"
    txns.append(Transaction(customer_id=cid, ts=now - timedelta(days=75),
                            amount=float(balance), type="purchase",
                            merchant_category=anchor_cat))

    # Recent purchases over the last 30 days (drives velocity / trend / category mix)
    recent = cfg["recent_spend"]
    n_recent = 8
    cats = (["mall", "mall", "hotel", "dining"] if cfg["mall_heavy"]
            else ["grocery", "fuel", "dining", "pharmacy"])
    for i in range(n_recent):
        share = recent / n_recent
        amt = round(share * random.uniform(0.6, 1.4), 2)
        day = random.randint(0, 29) if i else random.randint(0, 6)  # ensure 1 in last week
        txns.append(Transaction(customer_id=cid, ts=now - timedelta(days=day),
                                amount=amt, type="purchase",
                                merchant_category=random.choice(cats)))

    # Payments over the last 25 days that offset recent spend (keeps net ≈ balance)
    payments = cfg["recent_payments"]
    for i in range(3):
        txns.append(Transaction(customer_id=cid, ts=now - timedelta(days=5 + i * 8),
                                amount=round(payments / 3, 2), type="payment",
                                merchant_category=None))
    return txns


def _make_location_events(cfg: dict, now: datetime) -> list:
    """Seed hotspot dwell events over the last 30 days (drives visit-frequency feature)."""
    cid = cfg["customer_id"]
    events = []
    for i in range(cfg["hotspot_visits"]):
        events.append(LocationEvent(
            customer_id=cid,
            ts=now - timedelta(days=random.randint(0, 29), hours=random.randint(0, 23)),
            lat=28.4595 + random.uniform(-0.02, 0.02),
            lon=77.0266 + random.uniform(-0.02, 0.02),
            dwell_seconds=random.randint(40, 240),
            matched_poi_type="mall",
            matched_poi_name="Demo Mall",
        ))
    return events


def seed_demo_data() -> None:
    """Seed the demo users with static transaction + location history (idempotent)."""
    logger.info("Function: seed_demo_data()")
    with SessionLocal() as session:
        count = session.scalar(select(func.count()).select_from(User))
        if count and count > 0:
            logger.info(f"✓ Users already present ({count}), skipping seed")
            return

        random.seed(42)  # deterministic, reproducible history
        now = now_naive()

        for cfg in DEMO_USERS:
            # Route every demo user to DEMO_USER_EMAIL when configured (so evaluating
            # any customer emails you); otherwise fall back to the placeholder address.
            email = os.getenv("DEMO_USER_EMAIL") or cfg["email"]
            session.add(User(
                customer_id=cfg["customer_id"], name=cfg["name"], email=email,
                credit_score=cfg["credit_score"], annual_income=float(cfg["annual_income"]),
                credit_limit=float(cfg["credit_limit"]),
                account_open_date=now - timedelta(days=cfg["tenure_days"]),
                status="active",
            ))
            for t in _make_transactions(cfg, now):
                session.add(t)
            for e in _make_location_events(cfg, now):
                session.add(e)

        session.commit()
        logger.info(f"✓ Seeded {len(DEMO_USERS)} users with transaction + location history")
