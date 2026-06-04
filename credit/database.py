"""
Database setup - SQLite engine, session factory, table creation and seeding
"""
import os
import logging
from pathlib import Path

from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker

from credit.models import Base, DummyUser

logger = logging.getLogger(__name__)

# SQLite file lives at the repo root (one level above this package)
DB_PATH = Path(__file__).parent.parent / "geosmart.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    """Create all tables if they do not already exist."""
    logger.info("=" * 60)
    logger.info("Initializing database")
    logger.info(f"Function: init_db()")
    logger.info(f"Database URL: {DATABASE_URL}")
    Base.metadata.create_all(engine)
    logger.info(f"✓ Tables ensured: {list(Base.metadata.tables.keys())}")
    logger.info("=" * 60)


def seed_dummy_user() -> None:
    """
    Insert the single demo user if the table is empty (idempotent).

    Default profile (score 760, util ~26.7%) is tuned to hit the credit
    *increase* branch when the user is inside a high-spend hotspot.
    """
    logger.info("Function: seed_dummy_user()")
    with SessionLocal() as session:
        count = session.scalar(select(func.count()).select_from(DummyUser))
        if count and count > 0:
            logger.info(f"✓ Dummy user already present ({count} user(s)), skipping seed")
            return

        user = DummyUser(
            customer_id="CUST001",
            name="Aarav Sharma",
            email=os.getenv("DEMO_USER_EMAIL", "aarav@example.com"),
            credit_score=760,
            current_limit=150000.0,
            current_spend=40000.0,
        )
        session.add(user)
        session.commit()
        logger.info(f"✓ Seeded dummy user: {user.customer_id} ({user.name})")
