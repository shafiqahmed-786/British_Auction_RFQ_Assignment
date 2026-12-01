# High-Level Design — British Auction in RFQ System

## 1. Project Overview
A simplified RFQ (Request for Quotation) system in which buyers create freight
RFQs and suppliers compete in a **British Auction**: suppliers continuously
lower their prices, and late qualifying activity automatically extends the
auction — never beyond an absolute forced-close deadline.

## 2. Problem Statement
In a plain RFQ, suppliers submit one quote and the buyer picks the cheapest.
That leaves money on the table: a supplier who would have undercut a rival
never gets the chance. A British Auction fixes this by keeping the auction
open while suppliers are still actively improving prices, with a hard stop so
the process always ends. The system must therefore (a) rank suppliers live,
(b) extend the close time only on qualifying late events, (c) cap every
extension at the forced close, and (d) keep a complete, auditable history.

## 3. Functional Scope
- Buyer creates an RFQ with British Auction config (X, Y, trigger type).
- Suppliers submit bids (freight + origin + destination); total is computed.
- Live rankings L1/L2/L3…, tie-broken by earliest bid time.
- Extension engine for BID_RECEIVED / ANY_RANK_CHANGE / L1_RANK_CHANGE.
- Forced close: absolute deadline; statuses UPCOMING / ACTIVE / CLOSED / FORCE_CLOSED.
- Listing, details, bid submission, bid history, activity timeline.
- Out of scope: real authentication, payments, email notifications, multi-currency.

## 4. System Architecture
Modular monolith: one Flask app, Jinja templates + Bootstrap 5 frontend,
SQLite database, REST JSON APIs between frontend and backend.

```mermaid
flowchart TB
    Browser[Browser — Jinja templates + Bootstrap 5 + vanilla JS]
    Browser -->|REST JSON| API[Flask blueprints: pages + api]
    API --> BidSvc[Bid Service]
    API --> AuctionSvc[Auction Service — status, rankings, extension engine]
    BidSvc --> AuctionSvc
    BidSvc --> DB[(SQLite — SQLAlchemy models)]
    AuctionSvc --> DB
    API --> DB
```

## 5. Major Components
| Component | Responsibility |
|---|---|
| `routes/pages.py` | Server-rendered pages: dashboard, create, details, bid |
| `routes/api.py` | REST endpoints, request validation, JSON responses |
| `services/bid_service.py` | Bid validation, persistence, ranking-change detection |
| `services/auction_service.py` | Status, rankings, extension engine, activity logging |
| `models/models.py` | RFQ, Supplier, Bid, AuctionExtension, ActivityLog |
| `utils/time_utils.py` | UTC parsing/formatting; server time is authoritative |

## 6. Backend Module Responsibilities
- **Models**: schema, FKs, indexes, `Numeric(12,2)` money, immutable bids.
- **Auction service**: pure, time-parameterised logic (`now` argument) so tests
  control time; `compute_status`, `get_rankings`, `evaluate_extension`.
- **Bid service**: enforces ACTIVE-only bidding, total > 0, charges ≥ 0,
  strictly-improving bids; captures rankings before/after; calls the engine.
- **Routes**: thin — validate input, call services, serialise output.

## 7. Auction Extension Workflow
1. Bid arrives in the last X minutes before the current close.
2. Trigger evaluated against the RFQ's configured type.
3. `new_close = min(current_close + Y, forced_close)`; extend only if it is
   later than the current close.
4. One `AuctionExtension` row + one `AUCTION_EXTENDED` activity log row are
   written in the same transaction as the bid; `bid.extension_processed`
   prevents duplicate processing of the same bid.

## 8. Bid Submission Workflow
```mermaid
sequenceDiagram
    participant S as Supplier (browser)
    participant B as Backend (Flask API)
    participant V as Bid Service (validation)
    participant R as Rankings (auction service)
    participant E as Extension Engine
    participant D as SQLite DB
    S->>B: POST /api/rfqs/{id}/bids
    B->>V: validate bid (active? total>0? improving?)
    V->>R: get rankings BEFORE bid
    R-->>V: rankings before, L1 before
    V->>D: save immutable bid
    V->>R: recalculate rankings AFTER bid
    R-->>V: rankings after, L1 after
    V->>E: evaluate trigger (BID_RECEIVED / ANY_RANK_CHANGE / L1_RANK_CHANGE)
    E->>D: extend close (capped at forced close) if qualifying
    V->>D: save activity logs (BID_SUBMITTED, RANK_CHANGE, L1_CHANGE, AUCTION_EXTENDED)
    V-->>B: bid + rankings + extension (or null)
    B-->>S: 201 JSON response
```

## 9. Forced Close Workflow
- `forced_close` must be later than the initial `bid_close` (validated at creation).
- Every extension is capped: `new_close = min(current_close + Y, forced_close)`.
- Status is computed server-side from server time: `now >= forced_close` →
  FORCE_CLOSED; `now >= bid_close` (and < forced) → CLOSED; before start →
  UPCOMING; otherwise ACTIVE. Bids are rejected unless status is ACTIVE.

## 10. Database Overview
Five tables: `rfqs`, `suppliers`, `bids` (immutable history), `auction_extensions`,
`auction_activity_logs`. See `DATABASE_SCHEMA.md` for the full schema and ER diagram.

## 11. API Overview
See `API_DOCUMENTATION.md`. Key endpoints: `GET/POST /api/rfqs`,
`GET /api/rfqs/<id>/details`, `GET/POST /api/rfqs/<id>/bids`,
`GET /api/rfqs/<id>/rankings`, `GET /api/rfqs/<id>/status`,
`GET /api/rfqs/<id>/activity`, `GET/POST /api/suppliers`.

## 12. Assumptions and Limitations
See `ASSUMPTIONS.md`. Headlines: all times UTC (naive UTC datetimes); demo
supplier selector instead of real authentication; no background scheduler —
status and close events are evaluated on each request from server time, which
is sufficient for an MVP because every read and every bid re-derives status.
