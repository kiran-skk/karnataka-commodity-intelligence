"""Database schema. Commodity-agnostic: new commodities are rows, not tables."""
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# Allowed price categories. Never mix them in one series without labelling.
PRICE_TYPES = ("mandi", "farmgate", "auction", "wholesale", "retail", "international_benchmark")


class Commodity(Base):
    __tablename__ = "commodities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commodity_name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="plantation")
    standard_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    varieties: Mapped[list["Variety"]] = relationship(back_populates="commodity")


class Market(Base):
    __tablename__ = "markets"
    __table_args__ = (UniqueConstraint("market_name", "district", "state", name="uq_market"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    market_name: Mapped[str] = mapped_column(String(150), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="Karnataka")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_market_code: Mapped[str | None] = mapped_column(String(100))


class Variety(Base):
    __tablename__ = "varieties"
    __table_args__ = (
        UniqueConstraint("commodity_id", "variety_name", "grade", "product_form", name="uq_variety"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commodity_id: Mapped[int] = mapped_column(ForeignKey("commodities.id"), nullable=False)
    variety_name: Mapped[str] = mapped_column(String(100), nullable=False)
    grade: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    product_form: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    description: Mapped[str | None] = mapped_column(Text)

    commodity: Mapped[Commodity] = relationship(back_populates="varieties")


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    licence_information: Mapped[str | None] = mapped_column(Text)
    last_successful_fetch: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PriceObservation(Base):
    __tablename__ = "price_observations"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "commodity_id",
            "market_id",
            "variety_id",
            "arrival_date",
            "price_type",
            name="uq_observation",
        ),
        Index("ix_obs_commodity_date", "commodity_id", "arrival_date"),
        Index("ix_obs_market_date", "market_id", "arrival_date"),
        Index("ix_obs_variety_date", "variety_id", "arrival_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commodity_id: Mapped[int] = mapped_column(ForeignKey("commodities.id"), nullable=False)
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id"), nullable=False)
    arrival_date: Mapped[date] = mapped_column(Date, nullable=False)
    variety_id: Mapped[int] = mapped_column(ForeignKey("varieties.id"), nullable=False)
    grade: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    product_form: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    price_type: Mapped[str] = mapped_column(String(30), nullable=False, default="mandi")
    # Normalised prices (INR per normalised_unit). Modal may be NULL when a source reports only a range.
    min_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    max_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    modal_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    arrivals: Mapped[float | None] = mapped_column(Numeric(14, 2))
    # Exactly as the source reported them.
    original_min_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    original_max_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    original_modal_price: Mapped[float | None] = mapped_column(Numeric(14, 2))
    original_currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    original_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    normalised_currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    normalised_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    # True only for prices converted from another currency: never shown as a local market price.
    is_converted_reference: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    source_record_id: Mapped[str | None] = mapped_column(String(200))
    conversion_method: Mapped[str | None] = mapped_column(Text)
    conversion_rate: Mapped[float | None] = mapped_column(Numeric(14, 6))
    conversion_date: Mapped[date | None] = mapped_column(Date)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    commodity: Mapped[Commodity] = relationship()
    market: Mapped[Market] = relationship()
    variety: Mapped[Variety] = relationship()


class IngestionLog(Base):
    __tablename__ = "ingestion_logs"
    __table_args__ = (Index("ix_ingestion_started", "started_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    commodity_id: Mapped[int | None] = mapped_column(ForeignKey("commodities.id"))
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    job_type: Mapped[str] = mapped_column(String(30), nullable=False)  # daily | backfill | import
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_fetched: Mapped[int] = mapped_column(Integer, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, default=0)
    records_updated: Mapped[int] = mapped_column(Integer, default=0)
    records_rejected: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    error_message: Mapped[str | None] = mapped_column(Text)
    # Sample of rejected rows and reasons, for the Data Health page.
    rejection_samples: Mapped[str | None] = mapped_column(Text)


class IngestionCheckpoint(Base):
    """Resumable backfill state: one row per (source, job key)."""

    __tablename__ = "ingestion_checkpoints"
    __table_args__ = (UniqueConstraint("source", "job_key", name="uq_checkpoint"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    job_key: Mapped[str] = mapped_column(String(300), nullable=False)
    next_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_records: Mapped[int | None] = mapped_column(Integer)
    is_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
