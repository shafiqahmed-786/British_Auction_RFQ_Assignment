# British Auction in RFQ System

A simplified RFQ (Request for Quotation) system with **British Auction**
bidding: suppliers continuously lower their prices, late qualifying activity
automatically extends the auction (never beyond a forced-close deadline),
and live L1/L2/L3 rankings, full bid history, and an activity timeline keep
everything auditable.

## Features
- Buyer RFQ creation with British Auction config: trigger window X (minutes),
  extension duration Y (minutes), trigger type
  (`BID_RECEIVED` / `ANY_RANK_CHANGE` / `L1_RANK_CHANGE`), forced close time.
- Supplier bidding with live total calculation; bids must be strictly
  improving and above ₹0; every bid is stored as an immutable history record.
- Automatic rankings (L1 = lowest best bid, ties broken by earliest bid time).
- Extension engine: `new_close = min(current_close + Y, forced_close)`,
  only inside the trigger window, idempotent per bid, transactional.
- Forced close: absolute deadline; statuses `UPCOMING` / `ACTIVE` / `CLOSED` /
  `FORCE_CLOSED` computed server-side from server time (UTC).
- Dashboard with search, status filter, refresh; auction details with live
  countdown, rankings, bid history, activity timeline; supplier bid page.
- Seeded demo data: 5 RFQs, 6 suppliers, bids in every status, and one
  auction with a recorded extension.

## Technology Stack
Python 3.11+ · Flask 3 · Flask-SQLAlchemy · SQLite · pytest · HTML5/CSS3 ·
Bootstrap 5 · vanilla JavaScript. No Docker, no paid APIs, no auth beyond a
demo supplier selector.

## Project Structure
```
british-auction-rfq/
├── backend/
│   ├── app/            # __init__.py (factory), config.py, models/, routes/, services/, utils/
│   ├── tests/          # pytest suite (test_auction.py)
│   ├── requirements.txt
│   ├── run.py          # Flask entry point
│   └── seed.py         # demo data (times relative to now)
├── frontend/
│   ├── templates/      # base, index, create, detail, bid (Jinja)
│   └── static/         # css/style.css, js/app.js
├── docs/               # HLD.md, DATABASE_SCHEMA.md, API_DOCUMENTATION.md, ASSUMPTIONS.md
├── screenshots/        # (add screenshots of the running app here)
├── README.md, SUBMISSION_CHECKLIST.md, run.sh, run.bat
```

## Prerequisites
- Python 3.11+ (tested on 3.12)
- pip

## Installation & Setup
```bash
cd british-auction-rfq
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Database & Sample Data
```bash
cd backend
python3 seed.py                  # creates backend/instance/app.db with demo data
```

## How to Run
```bash
cd backend
python3 run.py                   # http://127.0.0.1:5000
# or from the project root:
./run.sh                         # Linux/macOS
run.bat                          # Windows
```

## How to Run Tests
```bash
cd backend
python3 -m pytest tests/ -v
```
Tests use an in-memory SQLite database and controlled timestamps (no waiting).

## Demo Instructions
1. Open http://127.0.0.1:5000 — the dashboard shows 5 seeded RFQs in all
   four statuses.
2. Open **RFQ-2026-002** (Chennai Port → Bengaluru): it already has a
   recorded 5-minute extension in its activity timeline.
3. Submit a bid on **RFQ-2026-001** (active): pick a supplier, enter charges,
   watch the total calculate live, submit, and see rankings update.
4. **Test an extension quickly**: on Create RFQ, click
   *"Fill demo times (closes in 12 min)"* — this creates an RFQ closing in
   12 minutes with X=10, Y=5. Submit any bid within the last 10 minutes and
   the close moves +5 minutes (capped at the forced close, 42 min out).
   Submit another bid in the new window and it extends again.
5. Try an invalid bid (e.g. higher than your previous best) to see the
   rejection message.

## API Overview
`GET/POST /api/rfqs` · `GET /api/rfqs/<id>` · `GET /api/rfqs/<id>/details` ·
`GET/POST /api/suppliers` · `GET/POST /api/rfqs/<id>/bids` ·
`GET /api/rfqs/<id>/rankings` · `GET /api/rfqs/<id>/status` ·
`GET /api/rfqs/<id>/activity`. Full details in `docs/API_DOCUMENTATION.md`.

## Screenshots
See `screenshots/` (capture the dashboard, create-RFQ form, auction details
with rankings/timeline, and the bid page after running the app).

## Known Limitations
- Demo supplier selector instead of real authentication.
- No background scheduler — status is derived from server time on every
  request (correct for the MVP; see `docs/ASSUMPTIONS.md`).
- No email notifications; single currency (INR); Flask dev server only.
