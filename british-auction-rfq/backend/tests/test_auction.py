"""Pytest suite for the British Auction RFQ system (16+ tests).

Time is controlled by passing ``now`` explicitly to the service layer, so
no test waits on real time.
"""
import sys
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

sys.path.insert(0, __file__.rsplit("/tests/", 1)[0])

from app import create_app
from app.config import TestConfig
from app.models import db, RFQ, Supplier, Bid, AuctionExtension, ActivityLog
from app.services.auction_service import compute_status, get_rankings
from app.services.bid_service import BidError, place_bid

BASE = datetime(2026, 12, 1, 12, 0, 0)  # fixed "now" for tests


@pytest.fixture()
def app():
    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def _supplier(name="Supplier A"):
    s = Supplier(name=name)
    db.session.add(s)
    db.session.flush()
    return s


import itertools

_counter = itertools.count(1)


def _rfq(trigger="BID_RECEIVED", x=10, y=5, start=None, close=None, forced=None):
    r = RFQ(name="Test RFQ", reference_id=f"RFQ-T-{next(_counter)}",
            bid_start=start or BASE - timedelta(hours=1),
            bid_close=close or BASE + timedelta(hours=1),
            original_bid_close=close or BASE + timedelta(hours=1),
            forced_close=forced or BASE + timedelta(hours=2),
            pickup_date=BASE.date(), trigger_window_minutes=x,
            extension_duration_minutes=y, trigger_type=trigger)
    db.session.add(r)
    db.session.flush()
    return r


def _bid(rfq, supplier, total, now=BASE, freight=None):
    f = Decimal(str(freight if freight is not None else total - 200))
    return place_bid(rfq, supplier.id, f, Decimal("100"), Decimal("100"),
                     "2 days", "Valid 7 days", now=now)


# --- 1. RFQ creation -------------------------------------------------------
def test_rfq_creation_success(client):
    resp = client.post("/api/rfqs", json={
        "name": "Delhi FTL", "reference_id": "RFQ-100",
        "bid_start": "2026-12-01T10:00:00", "bid_close": "2026-12-01T18:00:00",
        "forced_close": "2026-12-01T18:30:00", "pickup_date": "2026-12-05",
        "british_auction_enabled": True, "trigger_window_minutes": 10,
        "extension_duration_minutes": 5, "trigger_type": "BID_RECEIVED"})
    assert resp.status_code == 201
    assert resp.json["reference_id"] == "RFQ-100"
    assert resp.json["status"] in ("UPCOMING", "ACTIVE", "CLOSED", "FORCE_CLOSED")


def test_invalid_forced_close(client):
    resp = client.post("/api/rfqs", json={
        "name": "Bad", "reference_id": "RFQ-101",
        "bid_start": "2026-12-01T10:00:00", "bid_close": "2026-12-01T18:00:00",
        "forced_close": "2026-12-01T17:00:00", "pickup_date": "2026-12-05",
        "trigger_window_minutes": 10, "extension_duration_minutes": 5,
        "trigger_type": "BID_RECEIVED"})
    assert resp.status_code == 400
    assert "Forced close" in resp.json["error"]


def test_invalid_trigger_window_and_extension(client):
    for x, y in [(0, 5), (10, 0), (-3, -1)]:
        resp = client.post("/api/rfqs", json={
            "name": "Bad", "reference_id": f"RFQ-X{x}-{y}",
            "bid_start": "2026-12-01T10:00:00", "bid_close": "2026-12-01T18:00:00",
            "forced_close": "2026-12-01T18:30:00", "pickup_date": "2026-12-05",
            "trigger_window_minutes": x, "extension_duration_minutes": y,
            "trigger_type": "BID_RECEIVED"})
        assert resp.status_code == 400


# --- 2. Bidding ------------------------------------------------------------
def test_bid_submission_success(app):
    r, a = _rfq(), _supplier()
    bid, rankings, ext = _bid(r, a, 15000)
    assert bid.total_bid == Decimal("15000")
    assert rankings[0]["supplier_name"] == "Supplier A"
    assert Bid.query.count() == 1


def test_zero_or_invalid_bid_rejected(app):
    r, a = _rfq(), _supplier()
    for freight, origin, dest in [(0, 0, 0), (-100, 100, 100), ("abc", 100, 100)]:
        with pytest.raises(BidError):
            place_bid(r, a.id, freight, origin, dest, now=BASE)
    assert Bid.query.count() == 0


def test_non_improving_bid_rejected(app):
    r, a = _rfq(), _supplier()
    _bid(r, a, 15000)
    with pytest.raises(BidError, match="must be lower"):
        _bid(r, a, 16000)
    with pytest.raises(BidError, match="must be lower"):
        _bid(r, a, 15000)  # equal is not an improvement
    assert Bid.query.count() == 1


def test_ranking_updates(app):
    r = _rfq()
    a, b, c = _supplier("A"), _supplier("B"), _supplier("C")
    _bid(r, a, 18000)
    _bid(r, b, 16500)
    _bid(r, c, 15000)
    ranks = get_rankings(r)
    assert [x["rank_label"] for x in ranks] == ["L1", "L2", "L3"]
    assert ranks[0]["supplier_name"] == "C"
    _bid(r, a, 14000)  # A improves to L1
    ranks = get_rankings(r)
    assert ranks[0]["supplier_name"] == "A" and ranks[0]["rank_label"] == "L1"


def test_ranking_tie_break_by_time(app):
    r = _rfq()
    a, b = _supplier("A"), _supplier("B")
    _bid(r, a, 15000, now=BASE)
    _bid(r, b, 15000, now=BASE + timedelta(minutes=1))
    ranks = get_rankings(r)
    assert ranks[0]["supplier_name"] == "A"  # earlier bid wins the tie


# --- 3. Extension engine ---------------------------------------------------
def _window_rfq(trigger, x=10, y=5, forced_offset=120):
    # closes BASE+60min; window opens BASE+50min
    return _rfq(trigger=trigger, x=x, y=y,
                close=BASE + timedelta(minutes=60),
                forced=BASE + timedelta(minutes=forced_offset))


def test_bid_received_extension(app):
    r = _window_rfq("BID_RECEIVED")
    a = _supplier()
    _bid(r, a, 15000, now=BASE + timedelta(minutes=55))
    assert r.bid_close == BASE + timedelta(minutes=65)
    assert AuctionExtension.query.count() == 1


def test_any_rank_change_extension(app):
    r = _window_rfq("ANY_RANK_CHANGE")
    a, b = _supplier("A"), _supplier("B")
    _bid(r, a, 18000, now=BASE)  # outside window, no extension
    assert r.bid_close == BASE + timedelta(minutes=60)
    _bid(r, b, 17000, now=BASE + timedelta(minutes=55))  # rank change in window
    assert r.bid_close == BASE + timedelta(minutes=65)


def test_any_rank_change_no_extension_when_no_rank_change(app):
    r = _window_rfq("ANY_RANK_CHANGE")
    a = _supplier("A")
    _bid(r, a, 18000, now=BASE)
    _bid(r, a, 17000, now=BASE + timedelta(minutes=55))  # same supplier stays L1
    assert r.bid_close == BASE + timedelta(minutes=60)
    assert AuctionExtension.query.count() == 0


def test_l1_rank_change_extension(app):
    r = _window_rfq("L1_RANK_CHANGE")
    a, b = _supplier("A"), _supplier("B")
    _bid(r, a, 18000, now=BASE)
    _bid(r, b, 17000, now=BASE + timedelta(minutes=55))  # L1 changes A -> B
    assert r.bid_close == BASE + timedelta(minutes=65)


def test_l1_no_extension_when_l1_unchanged(app):
    r = _window_rfq("L1_RANK_CHANGE")
    a, b = _supplier("A"), _supplier("B")
    _bid(r, a, 15000, now=BASE)
    _bid(r, b, 16000, now=BASE + timedelta(minutes=55))  # B is L2, L1 stays A
    assert r.bid_close == BASE + timedelta(minutes=60)
    assert AuctionExtension.query.count() == 0


def test_no_extension_outside_window(app):
    r = _window_rfq("BID_RECEIVED")
    a = _supplier()
    _bid(r, a, 15000, now=BASE + timedelta(minutes=30))  # window opens at +50
    assert r.bid_close == BASE + timedelta(minutes=60)
    assert AuctionExtension.query.count() == 0


def test_extension_capped_at_forced_close(app):
    r = _window_rfq("BID_RECEIVED", y=15, forced_offset=70)  # close+15=75 > forced 70
    a = _supplier()
    _bid(r, a, 15000, now=BASE + timedelta(minutes=55))
    assert r.bid_close == BASE + timedelta(minutes=70)  # capped, never beyond forced
    # A second bid in the (now tiny) window cannot push past forced close.
    b = _supplier("B")
    _bid(r, b, 14000, now=BASE + timedelta(minutes=68))
    assert r.bid_close == BASE + timedelta(minutes=70)


# --- 4. Closure ------------------------------------------------------------
def test_bid_after_closure_rejected(app):
    r = _rfq(close=BASE + timedelta(minutes=10), forced=BASE + timedelta(hours=2))
    a = _supplier()
    with pytest.raises(BidError, match="not active"):
        _bid(r, a, 15000, now=BASE + timedelta(minutes=11))
    with pytest.raises(BidError):
        _bid(r, a, 15000, now=BASE - timedelta(hours=2))  # before start


def test_closed_status(app):
    r = _rfq(close=BASE - timedelta(minutes=10), forced=BASE + timedelta(hours=2))
    assert compute_status(r, BASE) == "CLOSED"


def test_force_closed_status(app):
    r = _rfq(close=BASE - timedelta(hours=2), forced=BASE - timedelta(minutes=10))
    assert compute_status(r, BASE) == "FORCE_CLOSED"
    r2 = _rfq(close=BASE - timedelta(minutes=10), forced=BASE + timedelta(hours=2))
    assert compute_status(r2, BASE) == "CLOSED"  # ordinary close, not forced


def test_activity_log_creation(app):
    r = _window_rfq("BID_RECEIVED")
    a = _supplier()
    _bid(r, a, 15000, now=BASE + timedelta(minutes=55))
    events = {log.event_type for log in ActivityLog.query.filter_by(rfq_id=r.id).all()}
    assert "BID_SUBMITTED" in events
    assert "AUCTION_EXTENDED" in events
    ext = AuctionExtension.query.filter_by(rfq_id=r.id).first()
    assert ext is not None and ext.trigger_type == "BID_RECEIVED"
    assert ext.previous_close == BASE + timedelta(minutes=60)
    assert ext.new_close == BASE + timedelta(minutes=65)


def test_api_endpoints_round_trip(client):
    resp = client.post("/api/rfqs", json={
        "name": "API RFQ", "reference_id": "RFQ-API-1",
        "bid_start": "2026-12-01T00:00:00", "bid_close": "2027-12-01T00:00:00",
        "forced_close": "2027-12-02T00:00:00", "pickup_date": "2027-12-05",
        "trigger_window_minutes": 10, "extension_duration_minutes": 5,
        "trigger_type": "BID_RECEIVED"})
    assert resp.status_code == 201
    rid = resp.json["id"]
    s = client.post("/api/suppliers", json={"name": "API Supplier"})
    assert s.status_code in (200, 201)
    bid = client.post(f"/api/rfqs/{rid}/bids", json={
        "supplier_id": s.json["id"], "freight_charges": 10000,
        "origin_charges": 1000, "destination_charges": 1000,
        "transit_time": "2 days", "validity": "Valid 7 days"})
    assert bid.status_code == 201, bid.json
    assert bid.json["bid"]["total_bid"] == 12000
    assert client.get(f"/api/rfqs/{rid}/rankings").json[0]["rank_label"] == "L1"
    assert client.get(f"/api/rfqs/{rid}/status").json["status"] == "ACTIVE"
    assert client.get(f"/api/rfqs/{rid}/activity").status_code == 200
    assert client.get(f"/api/rfqs/{rid}/details").status_code == 200
