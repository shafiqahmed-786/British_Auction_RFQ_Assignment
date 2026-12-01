"""Seed realistic demo data. Times are relative to now so the demo works
immediately after running. Idempotent: wipes demo tables first."""
import os
import sys
from datetime import timedelta
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.models import db, RFQ, Supplier, Bid, AuctionExtension, ActivityLog
from app.services.bid_service import place_bid
from app.services.auction_service import log_activity
from app.utils.time_utils import utcnow

SUPPLIERS = [
    ("SwiftLine Logistics", "ops@swiftline.example"),
    ("Meridian Freight Co.", "quotes@meridian.example"),
    ("BlueHarbor Carriers", "sales@blueharbor.example"),
    ("TransContinental Express", "bids@tce.example"),
    ("Apex Roadways", "hello@apex.example"),
    ("Nordic Cargo Ltd.", "team@nordic.example"),
]


def _rfq(name, ref, start, close, forced, pickup_days, trigger, x=10, y=5):
    r = RFQ(name=name, reference_id=ref, bid_start=start, bid_close=close,
            original_bid_close=close, forced_close=forced,
            pickup_date=(utcnow() + timedelta(days=pickup_days)).date(),
            british_auction_enabled=True, trigger_window_minutes=x,
            extension_duration_minutes=y, trigger_type=trigger)
    db.session.add(r)
    db.session.flush()
    log_activity(r.id, "RFQ_CREATED", f"RFQ '{name}' ({ref}) created.")
    return r


def seed():
    app = create_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        now = utcnow()
        suppliers = {}
        for name, email in SUPPLIERS:
            s = Supplier(name=name, contact_email=email)
            db.session.add(s)
            db.session.flush()
            suppliers[name] = s

        # 1 — ACTIVE, BID_RECEIVED, closes in 2h
        r1 = _rfq("Mumbai → Delhi FTL — Electronics Consignment", "RFQ-2026-001",
                  now - timedelta(hours=2), now + timedelta(hours=2),
                  now + timedelta(hours=3), 7, "BID_RECEIVED")
        place_bid(r1, suppliers["SwiftLine Logistics"].id, 12000, 1500, 1500,
                  "3 days", "Valid 7 days", now=now - timedelta(minutes=90))
        place_bid(r1, suppliers["Meridian Freight Co."].id, 11000, 1200, 1300,
                  "2 days", "Valid 7 days", now=now - timedelta(minutes=70))
        place_bid(r1, suppliers["BlueHarbor Carriers"].id, 10000, 1000, 1000,
                  "4 days", "Valid 5 days", now=now - timedelta(minutes=50))
        place_bid(r1, suppliers["Meridian Freight Co."].id, 9800, 1100, 1100,
                  "2 days", "Valid 7 days", now=now - timedelta(minutes=30))

        # 2 — ACTIVE, ANY_RANK_CHANGE, closes in ~8 min; a late bid extends it
        r2 = _rfq("Chennai Port → Bengaluru — Container Drayage", "RFQ-2026-002",
                  now - timedelta(hours=1), now + timedelta(minutes=8),
                  now + timedelta(hours=1), 5, "ANY_RANK_CHANGE")
        place_bid(r2, suppliers["Apex Roadways"].id, 14000, 2000, 2000,
                  "1 day", "Valid 3 days", now=now - timedelta(minutes=40))
        place_bid(r2, suppliers["TransContinental Express"].id, 13000, 1500, 1500,
                  "2 days", "Valid 7 days", now=now - timedelta(minutes=25))
        # Within the 10-min trigger window and changes the ranking -> extends by 5 min.
        place_bid(r2, suppliers["Nordic Cargo Ltd."].id, 11000, 1000, 1000,
                  "2 days", "Valid 7 days", now=now)

        # 3 — CLOSED at its ordinary close (close passed, forced close still ahead)
        r3 = _rfq("Kolkata → Guwahati — FMCG Distribution", "RFQ-2026-003",
                  now - timedelta(hours=5), now - timedelta(hours=1),
                  now + timedelta(hours=2), 10, "L1_RANK_CHANGE")
        place_bid(r3, suppliers["SwiftLine Logistics"].id, 16000, 2000, 2000,
                  "4 days", "Valid 7 days", now=now - timedelta(hours=4))
        place_bid(r3, suppliers["BlueHarbor Carriers"].id, 14500, 1500, 1500,
                  "3 days", "Valid 7 days", now=now - timedelta(hours=3))
        place_bid(r3, suppliers["Apex Roadways"].id, 13000, 1200, 1300,
                  "3 days", "Valid 5 days", now=now - timedelta(hours=2))

        # 4 — UPCOMING
        r4 = _rfq("Pune → Ahmedabad — Automotive Parts", "RFQ-2026-004",
                  now + timedelta(hours=2), now + timedelta(hours=5),
                  now + timedelta(hours=6), 12, "BID_RECEIVED")
        log_activity(r4.id, "AUCTION_STARTED", "Auction scheduled to start.")

        # 5 — FORCE_CLOSED (forced deadline passed)
        r5 = _rfq("Hyderabad → Vizag — Pharma Cold Chain", "RFQ-2026-005",
                  now - timedelta(hours=6), now - timedelta(hours=2),
                  now - timedelta(hours=1), 3, "BID_RECEIVED")
        place_bid(r5, suppliers["Meridian Freight Co."].id, 22000, 2500, 2500,
                  "2 days", "Valid 7 days", now=now - timedelta(hours=5))
        place_bid(r5, suppliers["Nordic Cargo Ltd."].id, 19500, 2000, 2000,
                  "1 day", "Valid 7 days", now=now - timedelta(hours=4))

        db.session.commit()
        print(f"Seeded {Supplier.query.count()} suppliers, {RFQ.query.count()} RFQs, "
              f"{Bid.query.count()} bids, {AuctionExtension.query.count()} extensions, "
              f"{ActivityLog.query.count()} activity logs.")


if __name__ == "__main__":
    seed()
