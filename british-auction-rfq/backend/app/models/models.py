"""Database models for the British Auction RFQ system."""
from datetime import datetime
from decimal import Decimal

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

TRIGGER_TYPES = ("BID_RECEIVED", "ANY_RANK_CHANGE", "L1_RANK_CHANGE")
STATUSES = ("UPCOMING", "ACTIVE", "CLOSED", "FORCE_CLOSED")


class RFQ(db.Model):
    __tablename__ = "rfqs"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    reference_id = db.Column(db.String(100), nullable=False, unique=True, index=True)
    bid_start = db.Column(db.DateTime, nullable=False)
    bid_close = db.Column(db.DateTime, nullable=False)  # current close (moves on extension)
    forced_close = db.Column(db.DateTime, nullable=False)
    pickup_date = db.Column(db.Date, nullable=False)
    british_auction_enabled = db.Column(db.Boolean, nullable=False, default=True)
    trigger_window_minutes = db.Column(db.Integer, nullable=False, default=10)
    extension_duration_minutes = db.Column(db.Integer, nullable=False, default=5)
    trigger_type = db.Column(db.String(30), nullable=False, default="BID_RECEIVED")
    original_bid_close = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    bids = db.relationship("Bid", backref="rfq", lazy="dynamic", cascade="all, delete-orphan")
    extensions = db.relationship("AuctionExtension", backref="rfq", lazy="dynamic", cascade="all, delete-orphan")
    activity_logs = db.relationship("ActivityLog", backref="rfq", lazy="dynamic", cascade="all, delete-orphan")


class Supplier(db.Model):
    __tablename__ = "suppliers"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, unique=True)
    contact_email = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    bids = db.relationship("Bid", backref="supplier", lazy="dynamic")


class Bid(db.Model):
    """Immutable bid-history record. One row per submitted bid, never updated."""
    __tablename__ = "bids"
    id = db.Column(db.Integer, primary_key=True)
    rfq_id = db.Column(db.Integer, db.ForeignKey("rfqs.id"), nullable=False, index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=False, index=True)
    freight_charges = db.Column(db.Numeric(12, 2), nullable=False)
    origin_charges = db.Column(db.Numeric(12, 2), nullable=False)
    destination_charges = db.Column(db.Numeric(12, 2), nullable=False)
    total_bid = db.Column(db.Numeric(12, 2), nullable=False, index=True)
    transit_time = db.Column(db.String(100))
    validity = db.Column(db.String(100))
    extension_processed = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    __table_args__ = (db.Index("ix_bids_rfq_supplier_created", "rfq_id", "supplier_id", "created_at"),)


class AuctionExtension(db.Model):
    __tablename__ = "auction_extensions"
    id = db.Column(db.Integer, primary_key=True)
    rfq_id = db.Column(db.Integer, db.ForeignKey("rfqs.id"), nullable=False, index=True)
    bid_id = db.Column(db.Integer, db.ForeignKey("bids.id"), nullable=True)
    previous_close = db.Column(db.DateTime, nullable=False)
    new_close = db.Column(db.DateTime, nullable=False)
    extension_minutes = db.Column(db.Integer, nullable=False)
    trigger_type = db.Column(db.String(30), nullable=False)
    reason = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class ActivityLog(db.Model):
    __tablename__ = "auction_activity_logs"
    id = db.Column(db.Integer, primary_key=True)
    rfq_id = db.Column(db.Integer, db.ForeignKey("rfqs.id"), nullable=False, index=True)
    bid_id = db.Column(db.Integer, db.ForeignKey("bids.id"), nullable=True)
    event_type = db.Column(db.String(50), nullable=False, index=True)
    # RFQ_CREATED, AUCTION_STARTED, BID_SUBMITTED, RANK_CHANGE, L1_CHANGE,
    # AUCTION_EXTENDED, AUCTION_CLOSED, AUCTION_FORCE_CLOSED
    message = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
