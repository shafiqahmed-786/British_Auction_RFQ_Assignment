"""Auction engine: status, rankings, and the British Auction extension engine.

All functions accept an explicit ``now`` (naive UTC datetime) so tests can
control time instead of waiting. Server time is authoritative in production.
"""
from datetime import timedelta
from decimal import Decimal

from ..models import db, RFQ, Bid, AuctionExtension, ActivityLog
from ..utils.time_utils import utcnow


def compute_status(rfq, now=None):
    """UPCOMING / ACTIVE / CLOSED / FORCE_CLOSED, derived from server time."""
    now = now or utcnow()
    if now < rfq.bid_start:
        return "UPCOMING"
    if now >= rfq.forced_close:
        return "FORCE_CLOSED"
    if now >= rfq.bid_close:
        return "CLOSED"
    return "ACTIVE"


def get_rankings(rfq):
    """Rank suppliers by their best (lowest) total bid.

    Tie-break: the supplier whose best bid was submitted earlier ranks first.
    Returns list of dicts with rank labels L1, L2, ...
    """
    bids = (Bid.query.filter_by(rfq_id=rfq.id)
            .order_by(Bid.total_bid.asc(), Bid.created_at.asc()).all())
    best = {}
    for b in bids:
        # bids arrive ordered by total asc, so first seen per supplier is best;
        # keep earliest-created among equal totals (already ordered).
        if b.supplier_id not in best:
            best[b.supplier_id] = b
    ordered = sorted(best.values(), key=lambda b: (b.total_bid, b.created_at))
    rankings = []
    for i, b in enumerate(ordered, start=1):
        rankings.append({
            "rank": i,
            "rank_label": f"L{i}",
            "supplier_id": b.supplier_id,
            "supplier_name": b.supplier.name,
            "best_bid": float(b.total_bid),
            "freight_charges": float(b.freight_charges),
            "origin_charges": float(b.origin_charges),
            "destination_charges": float(b.destination_charges),
            "transit_time": b.transit_time,
            "validity": b.validity,
            "last_bid_time": b.created_at.isoformat(),
            "best_bid_id": b.id,
        })
    return rankings


def _rank_map(rankings):
    return {r["supplier_id"]: r["rank"] for r in rankings}


def evaluate_extension(rfq, bid, rankings_before, l1_before, now=None):
    """Evaluate the configured trigger for one bid and extend if qualifying.

    Idempotent per bid (bid.extension_processed flag). Transactional: the
    caller commits. Returns the AuctionExtension or None.
    """
    now = now or utcnow()
    if bid.extension_processed:
        return None
    bid.extension_processed = True
    if not rfq.british_auction_enabled:
        return None
    if compute_status(rfq, now) != "ACTIVE":
        return None
    # Event must occur inside the trigger window before the current close.
    window_start = rfq.bid_close - timedelta(minutes=rfq.trigger_window_minutes)
    if not (window_start <= now < rfq.bid_close):
        return None

    rankings_after = get_rankings(rfq)
    l1_after = rankings_after[0]["supplier_id"] if rankings_after else None
    trigger = rfq.trigger_type
    reason = None
    if trigger == "BID_RECEIVED":
        reason = (f"Bid #{bid.id} received within last {rfq.trigger_window_minutes} "
                  f"minutes before closing (BID_RECEIVED).")
    elif trigger == "ANY_RANK_CHANGE":
        before, after = _rank_map(rankings_before), _rank_map(rankings_after)
        changed = any(before.get(s) != after.get(s) for s in set(before) | set(after))
        if not changed:
            return None
        reason = (f"Supplier ranking changed after bid #{bid.id} within last "
                  f"{rfq.trigger_window_minutes} minutes (ANY_RANK_CHANGE).")
    elif trigger == "L1_RANK_CHANGE":
        if l1_before == l1_after:
            return None
        reason = (f"L1 supplier changed after bid #{bid.id} within last "
                  f"{rfq.trigger_window_minutes} minutes (L1_RANK_CHANGE).")
    else:
        return None

    new_close = min(rfq.bid_close + timedelta(minutes=rfq.extension_duration_minutes),
                    rfq.forced_close)
    if new_close <= rfq.bid_close:
        return None  # Already at the forced-close cap; never extend beyond it.
    previous_close = rfq.bid_close
    rfq.bid_close = new_close
    ext = AuctionExtension(
        rfq_id=rfq.id, bid_id=bid.id, previous_close=previous_close,
        new_close=new_close, extension_minutes=rfq.extension_duration_minutes,
        trigger_type=trigger, reason=reason)
    db.session.add(ext)
    db.session.flush()
    log_activity(rfq.id, "AUCTION_EXTENDED",
                 f"Auction extended by {rfq.extension_duration_minutes} min "
                 f"({previous_close} -> {new_close}) — {reason}", bid_id=bid.id)
    return ext


def log_activity(rfq_id, event_type, message, bid_id=None, now=None):
    log = ActivityLog(rfq_id=rfq_id, bid_id=bid_id, event_type=event_type,
                      message=message, created_at=now or utcnow())
    db.session.add(log)
    return log


def refresh_status_logs(rfq, now=None):
    """Record AUCTION_CLOSED / AUCTION_FORCE_CLOSED once when the deadline passes."""
    now = now or utcnow()
    status = compute_status(rfq, now)
    if status == "CLOSED":
        exists = ActivityLog.query.filter_by(rfq_id=rfq.id, event_type="AUCTION_CLOSED").first()
        if not exists:
            log_activity(rfq.id, "AUCTION_CLOSED",
                         f"Auction closed at scheduled close time {rfq.bid_close}.", now=now)
    elif status == "FORCE_CLOSED":
        exists = ActivityLog.query.filter_by(rfq_id=rfq.id, event_type="AUCTION_FORCE_CLOSED").first()
        if not exists:
            log_activity(rfq.id, "AUCTION_FORCE_CLOSED",
                         f"Auction force-closed at forced close time {rfq.forced_close}.", now=now)
    return status
