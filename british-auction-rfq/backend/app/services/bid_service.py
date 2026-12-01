"""Bid submission service: validation, persistence, ranking, extension."""
from decimal import Decimal, InvalidOperation

from ..models import db, Bid, Supplier
from ..utils.time_utils import utcnow
from .auction_service import compute_status, evaluate_extension, get_rankings, log_activity


class BidError(ValueError):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def _to_decimal(value, field):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise BidError(f"{field} must be a number.")
    if d.is_nan() or d.is_infinite():
        raise BidError(f"{field} must be a number.")
    return d.quantize(Decimal("0.01"))


def place_bid(rfq, supplier_id, freight, origin, destination, transit_time=None,
              validity=None, now=None):
    """Validate and save a bid; recalculate rankings; run the extension engine.

    Raises BidError on any rule violation. Commits on success.
    """
    now = now or utcnow()
    if compute_status(rfq, now) != "ACTIVE":
        raise BidError("Auction is not active; bids cannot be submitted now.", 400)
    supplier = Supplier.query.get(supplier_id)
    if not supplier:
        raise BidError("Supplier not found.", 404)
    freight_d = _to_decimal(freight, "Freight charges")
    origin_d = _to_decimal(origin, "Origin charges")
    dest_d = _to_decimal(destination, "Destination charges")
    for label, val in (("Freight charges", freight_d), ("Origin charges", origin_d),
                       ("Destination charges", dest_d)):
        if val < 0:
            raise BidError(f"{label} cannot be negative.")
    total = freight_d + origin_d + dest_d
    if total <= 0:
        raise BidError("Total bid must be greater than zero.")

    # A supplier's new bid must strictly improve on their previous best.
    prev_best = (Bid.query.filter_by(rfq_id=rfq.id, supplier_id=supplier_id)
                 .order_by(Bid.total_bid.asc(), Bid.created_at.asc()).first())
    if prev_best is not None and total >= prev_best.total_bid:
        raise BidError(
            f"New bid ({total}) must be lower than your previous best bid "
            f"({prev_best.total_bid}).")

    rankings_before = get_rankings(rfq)
    l1_before = rankings_before[0]["supplier_id"] if rankings_before else None

    bid = Bid(rfq_id=rfq.id, supplier_id=supplier_id, freight_charges=freight_d,
              origin_charges=origin_d, destination_charges=dest_d, total_bid=total,
              transit_time=transit_time, validity=validity, created_at=now)
    db.session.add(bid)
    db.session.flush()  # assign bid.id so rankings/extension can reference it

    rankings_after = get_rankings(rfq)
    l1_after = rankings_after[0]["supplier_id"] if rankings_after else None
    log_activity(rfq.id, "BID_SUBMITTED",
                 f"{supplier.name} submitted a bid of ₹{total} "
                 f"(freight ₹{freight_d} + origin ₹{origin_d} + destination ₹{dest_d}).",
                 bid_id=bid.id, now=now)
    before_map = {r["supplier_id"]: r["rank"] for r in rankings_before}
    after_map = {r["supplier_id"]: r["rank"] for r in rankings_after}
    if any(before_map.get(s) != after_map.get(s) for s in set(before_map) | set(after_map)):
        log_activity(rfq.id, "RANK_CHANGE",
                     f"Supplier rankings changed after bid #{bid.id}.", bid_id=bid.id, now=now)
    if l1_before is not None and l1_after != l1_before:
        new_l1 = next(r for r in rankings_after if r["supplier_id"] == l1_after)
        log_activity(rfq.id, "L1_CHANGE",
                     f"L1 supplier changed to {new_l1['supplier_name']} after bid #{bid.id}.",
                     bid_id=bid.id, now=now)

    extension = evaluate_extension(rfq, bid, rankings_before, l1_before, now=now)
    db.session.commit()
    return bid, rankings_after, extension
