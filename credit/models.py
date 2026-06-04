"""
Database Models - SQLAlchemy 2.0 declarative models for the credit module
"""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all credit-module models."""
    pass


class DummyUser(Base):
    """
    A single synthetic customer used for the Version 1 demo.

    The credit form pre-fills from this record, and decisions are evaluated
    against the latest values stored here.
    """
    __tablename__ = "dummy_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str]
    email: Mapped[str]
    credit_score: Mapped[int]
    current_limit: Mapped[float]
    current_spend: Mapped[float]


class DecisionLog(Base):
    """An audit row written every time a credit decision is evaluated."""
    __tablename__ = "decision_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String, index=True)
    merchant_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    inside_geofence: Mapped[bool]
    utilization: Mapped[float]
    credit_score: Mapped[int]
    action: Mapped[str]
    current_limit: Mapped[float]
    recommended_limit: Mapped[float]
    change_pct: Mapped[float]
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc)
    )
