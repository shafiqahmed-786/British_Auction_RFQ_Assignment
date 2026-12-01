"""REST API routes."""
from datetime import datetime

from flask import Blueprint, jsonify, request

from ..models import db, RFQ, Supplier, Bid, AuctionExtension, ActivityLog, TRIGGER_TYPES
from ..services.auction_service import (compute_status, get_rankings, log_activity,
                                        refresh_status_logs)
from ..services.bid_service import BidError, place_bid
from ..utils.time_utils import iso, parse_iso, utcnow

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _rfq_dict(rfq, now=None):
    now = now or utcnow()
    status = refresh_status_logs(rfq, now)
    db.session.commit()
    rankings = get_rankings(rfq)
    lowest = rankings[0]["best_bid"] if rankings else None
    return {
        "id": rfq.id, "name": rfq.name, "reference_id": rfq.reference_id,
        "bid_start": iso(rfq.bid_start), "bid_close": iso(rfq.bid_close),
        "original_bid_close": iso(rfq.original_bid_close),
        "forced_close": iso(rfq.forced_close),
        "pickup_date": rfq.pickup_date.isoformat() if rfq.pickup_date else None,
        "british_auction_enabled": rfq.british_auction_enabled,
        "trigger_window_minutes": rfq.trigger_window_minutes,
        "extension_duration_minutes": rfq.extension_duration_minutes,
        "trigger_type": rfq.trigger_type,
        "status": status, "lowest_bid": lowest,
        "supplier_count": len(rankings),
        "bid_count": Bid.query.filter_by(rfq_id=rfq.id).count(),
        "created_at": iso(rfq.created_at),
    }


def _bid_dict(b):
    return {
        "id": b.id, "rfq_id": b.rfq_id, "supplier_id": b.supplier_id,
        "supplier_name": b.supplier.name,
        "freight_charges": float(b.freight_charges),
        "origin_charges": float(b.origin_charges),
        "destination_charges": float(b.destination_charges),
        "total_bid": float(b.total_bid),
        "transit_time": b.transit_time, "validity": b.validity,
        "created_at": iso(b.created_at),
    }


@api_bp.errorhandler(BidError)
def _bid_error(e):
    return jsonify({"error": e.args[0]}), e.status_code


@api_bp.route("/rfqs", methods=["GET"])
def list_rfqs():
    q = (request.args.get("q") or "").strip().lower()
    status_filter = (request.args.get("status") or "").strip().upper()
    now = utcnow()
    rfqs = RFQ.query.order_by(RFQ.created_at.desc()).all()
    out = []
    for r in rfqs:
        d = _rfq_dict(r, now)
        if q and q not in d["name"].lower() and q not in d["reference_id"].lower():
            continue
        if status_filter and d["status"] != status_filter:
            continue
        out.append(d)
    return jsonify(out)


@api_bp.route("/rfqs", methods=["POST"])
def create_rfq():
    data = request.get_json(force=True, silent=True) or {}
    errors = []
    name = (data.get("name") or "").strip()
    ref = (data.get("reference_id") or "").strip()
    if not name:
        errors.append("RFQ name is required.")
    if not ref:
        errors.append("RFQ reference ID is required.")
    bid_start = parse_iso(data.get("bid_start"))
    bid_close = parse_iso(data.get("bid_close"))
    forced_close = parse_iso(data.get("forced_close"))
    pickup_raw = (data.get("pickup_date") or "").strip()
    pickup = None
    if pickup_raw:
        try:
            pickup = datetime.strptime(pickup_raw[:10], "%Y-%m-%d").date()
        except ValueError:
            errors.append("Pickup / service date must be a valid date (YYYY-MM-DD).")
    else:
        errors.append("Pickup / service date is required.")
    if not bid_start:
        errors.append("Bid start date/time is required.")
    if not bid_close:
        errors.append("Bid close date/time is required.")
    if not forced_close:
        errors.append("Forced bid close date/time is required.")
    if bid_start and bid_close and bid_close <= bid_start:
        errors.append("Bid close must be later than bid start.")
    if bid_close and forced_close and forced_close <= bid_close:
        errors.append("Forced close must be later than the initial bid close.")
    try:
        x = int(data.get("trigger_window_minutes", 10))
        y = int(data.get("extension_duration_minutes", 5))
    except (TypeError, ValueError):
        errors.append("Trigger window and extension duration must be whole numbers.")
        x = y = 0
    if x < 1:
        errors.append("Trigger window (X) must be at least 1 minute.")
    if y < 1:
        errors.append("Extension duration (Y) must be at least 1 minute.")
    trigger = data.get("trigger_type", "BID_RECEIVED")
    if trigger not in TRIGGER_TYPES:
        errors.append(f"Trigger type must be one of {', '.join(TRIGGER_TYPES)}.")
    if ref and RFQ.query.filter_by(reference_id=ref).first():
        errors.append(f"Reference ID '{ref}' already exists.")
    if errors:
        return jsonify({"error": "; ".join(errors)}), 400

    rfq = RFQ(name=name, reference_id=ref, bid_start=bid_start, bid_close=bid_close,
              original_bid_close=bid_close, forced_close=forced_close, pickup_date=pickup,
              british_auction_enabled=bool(data.get("british_auction_enabled", True)),
              trigger_window_minutes=x, extension_duration_minutes=y, trigger_type=trigger)
    db.session.add(rfq)
    db.session.flush()
    log_activity(rfq.id, "RFQ_CREATED",
                 f"RFQ '{name}' ({ref}) created. Auction {bid_start} → {bid_close}, "
                 f"forced close {forced_close}, trigger {trigger} (X={x} min, Y={y} min).")
    db.session.commit()
    return jsonify(_rfq_dict(rfq)), 201


@api_bp.route("/rfqs/<int:rfq_id>", methods=["GET"])
def get_rfq(rfq_id):
    rfq = RFQ.query.get_or_404(rfq_id)
    return jsonify(_rfq_dict(rfq))


@api_bp.route("/rfqs/<int:rfq_id>/details", methods=["GET"])
def get_rfq_details(rfq_id):
    rfq = RFQ.query.get_or_404(rfq_id)
    d = _rfq_dict(rfq)
    d["rankings"] = get_rankings(rfq)
    d["bids"] = [_bid_dict(b) for b in
                 Bid.query.filter_by(rfq_id=rfq.id).order_by(Bid.created_at.desc()).all()]
    d["extensions"] = [{
        "id": e.id, "bid_id": e.bid_id, "previous_close": iso(e.previous_close),
        "new_close": iso(e.new_close), "extension_minutes": e.extension_minutes,
        "trigger_type": e.trigger_type, "reason": e.reason, "created_at": iso(e.created_at),
    } for e in AuctionExtension.query.filter_by(rfq_id=rfq.id).order_by(AuctionExtension.created_at).all()]
    d["activity"] = [{
        "id": a.id, "event_type": a.event_type, "message": a.message,
        "bid_id": a.bid_id, "created_at": iso(a.created_at),
    } for a in ActivityLog.query.filter_by(rfq_id=rfq.id).order_by(ActivityLog.created_at.desc()).all()]
    return jsonify(d)


@api_bp.route("/suppliers", methods=["GET"])
def list_suppliers():
    return jsonify([{"id": s.id, "name": s.name, "contact_email": s.contact_email}
                    for s in Supplier.query.order_by(Supplier.name).all()])


@api_bp.route("/suppliers", methods=["POST"])
def create_supplier():
    data = request.get_json(force=True, silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Supplier name is required."}), 400
    existing = Supplier.query.filter_by(name=name).first()
    if existing:
        return jsonify({"id": existing.id, "name": existing.name}), 200
    s = Supplier(name=name, contact_email=(data.get("contact_email") or "").strip() or None)
    db.session.add(s)
    db.session.commit()
    return jsonify({"id": s.id, "name": s.name}), 201


@api_bp.route("/rfqs/<int:rfq_id>/bids", methods=["GET"])
def list_bids(rfq_id):
    RFQ.query.get_or_404(rfq_id)
    bids = Bid.query.filter_by(rfq_id=rfq_id).order_by(Bid.created_at.desc()).all()
    return jsonify([_bid_dict(b) for b in bids])


@api_bp.route("/rfqs/<int:rfq_id>/bids", methods=["POST"])
def submit_bid(rfq_id):
    rfq = RFQ.query.get_or_404(rfq_id)
    data = request.get_json(force=True, silent=True) or {}
    try:
        bid, rankings, extension = place_bid(
            rfq, data.get("supplier_id"),
            data.get("freight_charges"), data.get("origin_charges"),
            data.get("destination_charges"),
            transit_time=data.get("transit_time"), validity=data.get("validity"))
    except BidError as e:
        return jsonify({"error": str(e)}), e.status_code
    return jsonify({
        "bid": _bid_dict(bid), "rankings": rankings,
        "extension": ({
            "previous_close": iso(extension.previous_close),
            "new_close": iso(extension.new_close),
            "extension_minutes": extension.extension_minutes,
            "trigger_type": extension.trigger_type, "reason": extension.reason,
        } if extension else None),
        "status": compute_status(rfq), "current_close": iso(rfq.bid_close),
    }), 201


@api_bp.route("/rfqs/<int:rfq_id>/rankings", methods=["GET"])
def get_rankings_api(rfq_id):
    rfq = RFQ.query.get_or_404(rfq_id)
    return jsonify(get_rankings(rfq))


@api_bp.route("/rfqs/<int:rfq_id>/status", methods=["GET"])
def get_status(rfq_id):
    rfq = RFQ.query.get_or_404(rfq_id)
    status = refresh_status_logs(rfq)
    db.session.commit()
    rankings = get_rankings(rfq)
    return jsonify({
        "id": rfq.id, "status": status, "server_time": iso(utcnow()),
        "bid_start": iso(rfq.bid_start), "bid_close": iso(rfq.bid_close),
        "forced_close": iso(rfq.forced_close),
        "lowest_bid": rankings[0]["best_bid"] if rankings else None,
        "supplier_count": len(rankings),
        "bid_count": Bid.query.filter_by(rfq_id=rfq.id).count(),
    })


@api_bp.route("/rfqs/<int:rfq_id>/activity", methods=["GET"])
def get_activity(rfq_id):
    RFQ.query.get_or_404(rfq_id)
    logs = ActivityLog.query.filter_by(rfq_id=rfq_id).order_by(ActivityLog.created_at.desc()).all()
    return jsonify([{"id": a.id, "event_type": a.event_type, "message": a.message,
                     "bid_id": a.bid_id, "created_at": iso(a.created_at)} for a in logs])
