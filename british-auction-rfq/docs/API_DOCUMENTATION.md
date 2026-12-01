# API Documentation — British Auction RFQ System

Base URL (local): `http://127.0.0.1:5000`. All responses are JSON.
All times are UTC, ISO-8601 (`YYYY-MM-DDTHH:MM:SS`). Money is in ₹ (INR),
returned as numbers with two decimals.

## Error responses
| Status | Meaning |
|---|---|
| 400 | Validation failed — body: `{"error": "<message>"}` |
| 404 | RFQ / supplier / resource not found |
| 500 | Unexpected server error |

## RFQs

### GET /api/rfqs
List all RFQs. Optional query params: `?q=<name or ref search>` and
`?status=UPCOMING|ACTIVE|CLOSED|FORCE_CLOSED`.
```json
[{ "id": 1, "name": "Mumbai → Delhi FTL", "reference_id": "RFQ-2026-001",
   "bid_start": "2026-12-01T10:00:00", "bid_close": "2026-12-01T18:00:00",
   "original_bid_close": "2026-12-01T18:00:00", "forced_close": "2026-12-01T18:30:00",
   "pickup_date": "2026-12-08", "british_auction_enabled": true,
   "trigger_window_minutes": 10, "extension_duration_minutes": 5,
   "trigger_type": "BID_RECEIVED", "status": "ACTIVE", "lowest_bid": 12000.0,
   "supplier_count": 3, "bid_count": 4 }]
```

### POST /api/rfqs — 201 on success
```json
{ "name": "Delhi FTL", "reference_id": "RFQ-2026-010",
  "bid_start": "2026-12-01T10:00:00", "bid_close": "2026-12-01T18:00:00",
  "forced_close": "2026-12-01T18:30:00", "pickup_date": "2026-12-05",
  "british_auction_enabled": true, "trigger_window_minutes": 10,
  "extension_duration_minutes": 5, "trigger_type": "BID_RECEIVED" }
```
Validation: all fields required; `bid_close > bid_start`;
`forced_close > bid_close`; X ≥ 1; Y ≥ 1; trigger type must be one of
`BID_RECEIVED`, `ANY_RANK_CHANGE`, `L1_RANK_CHANGE`; reference ID unique.

### GET /api/rfqs/<id> — single RFQ (same shape as list items)
### GET /api/rfqs/<id>/details — RFQ + `rankings`, `bids`, `extensions`, `activity`

## Suppliers

### GET /api/suppliers → `[{ "id": 1, "name": "SwiftLine Logistics", "contact_email": "…" }]`
### POST /api/suppliers — 201 (200 if the name already exists)
```json
{ "name": "New Carrier", "contact_email": "ops@example.com" }
```

## Bids

### GET /api/rfqs/<id>/bids — all bids, newest first
```json
[{ "id": 7, "supplier_name": "Meridian Freight Co.", "freight_charges": 9800.0,
   "origin_charges": 1100.0, "destination_charges": 1100.0, "total_bid": 12000.0,
   "transit_time": "2 days", "validity": "Valid 7 days", "created_at": "2026-12-01T12:30:00" }]
```

### POST /api/rfqs/<id>/bids — 201 on success
```json
{ "supplier_id": 2, "freight_charges": 9800, "origin_charges": 1100,
  "destination_charges": 1100, "transit_time": "2 days", "validity": "Valid 7 days" }
```
Rules: auction must be ACTIVE; total (freight + origin + destination) must be
> 0; each charge ≥ 0; the new total must be strictly lower than the supplier's
previous best bid. Success response:
```json
{ "bid": { "...": "…" }, "rankings": [ { "rank_label": "L1", "supplier_name": "…", "best_bid": 12000.0 } ],
  "extension": null, "status": "ACTIVE", "current_close": "2026-12-01T18:00:00" }
```
`extension` is an object (previous_close, new_close, extension_minutes,
trigger_type, reason) when the bid extended the auction, otherwise `null`.

## Rankings & Status

### GET /api/rfqs/<id>/rankings
```json
[{ "rank": 1, "rank_label": "L1", "supplier_id": 2, "supplier_name": "Meridian Freight Co.",
   "best_bid": 12000.0, "freight_charges": 9800.0, "origin_charges": 1100.0,
   "destination_charges": 1100.0, "transit_time": "2 days", "validity": "Valid 7 days",
   "last_bid_time": "2026-12-01T12:30:00" }]
```
Lowest best bid is L1; ties broken by earliest bid time.

### GET /api/rfqs/<id>/status
```json
{ "id": 1, "status": "ACTIVE", "server_time": "2026-12-01T12:00:00",
  "bid_start": "…", "bid_close": "…", "forced_close": "…",
  "lowest_bid": 12000.0, "supplier_count": 3, "bid_count": 4 }
```

### GET /api/rfqs/<id>/activity
```json
[{ "id": 3, "event_type": "AUCTION_EXTENDED",
   "message": "Auction extended by 5 min (…) — Bid #9 received within last 10 minutes…",
   "bid_id": 9, "created_at": "2026-12-01T12:55:00" }]
```
