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


class User(Base):
    """
    A synthetic customer.

    `credit_score` and `annual_income` are EXOGENOUS inputs (a bureau score +
    KYC), not derived from spend. Behavioural KPIs (utilization, velocity, etc.)
    are computed server-side from this user's transactions — see feature_engine.
    """
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str]
    email: Mapped[str]
    credit_score: Mapped[int]
    annual_income: Mapped[float]
    credit_limit: Mapped[float]
    account_open_date: Mapped[datetime]
    status: Mapped[str] = mapped_column(String, default="active")


class Transaction(Base):
    """A single card transaction (purchase or payment) for a user."""
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String, index=True)
    ts: Mapped[datetime] = mapped_column(index=True)
    amount: Mapped[float]
    type: Mapped[str] = mapped_column(String)  # 'purchase' | 'payment'
    merchant_category: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="posted")


class LocationEvent(Base):
    """
    A recorded dwell/location event. Seeded with history and (optionally) written
    live by the dwell tracker. Used to derive hotspot-visit frequency features.
    """
    __tablename__ = "location_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String, index=True)
    ts: Mapped[datetime] = mapped_column(index=True)
    lat: Mapped[float]
    lon: Mapped[float]
    dwell_seconds: Mapped[int] = mapped_column(default=0)
    matched_poi_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    matched_poi_name: Mapped[Optional[str]] = mapped_column(String, nullable=True)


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
    # Robustness / reproducibility additions
    ruleset_version: Mapped[str] = mapped_column(String, default="")
    risk_score: Mapped[float] = mapped_column(default=0.0)
    risk_band: Mapped[str] = mapped_column(String, default="")
    features_json: Mapped[str] = mapped_column(String, default="{}")
    arm: Mapped[str] = mapped_column(String, default="champion")
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc)
    )
