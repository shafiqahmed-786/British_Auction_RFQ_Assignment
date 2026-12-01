# Submission Checklist — British Auction in RFQ System

Source: `[Assignment] British Auction in RFQ System` PDF. Each requirement
maps to the file / feature / screen where it is implemented.

## A. RFQ Creation
| Requirement | Where |
|---|---|
| RFQ form: name, reference ID, bid start/close, forced close, pickup date, British Auction enabled, X, Y, trigger type | `frontend/templates/create.html`, `POST /api/rfqs` in `backend/app/routes/api.py` |
| Trigger types BID_RECEIVED / ANY_RANK_CHANGE / L1_RANK_CHANGE | `create.html` select; `backend/app/models/models.py` (`TRIGGER_TYPES`); `backend/app/services/auction_service.py` |
| Field validation (forced > close, close > start, X/Y ≥ 1) | `api.py` `create_rfq()`; tests in `backend/tests/test_auction.py` |

## B. Supplier Quote Submission
| Requirement | Where |
|---|---|
| Carrier, freight/origin/destination, transit, validity; Total = sum | `frontend/templates/bid.html` (live total), `backend/app/services/bid_service.py` |
| Bids only while ACTIVE; rejected after close | `bid_service.place_bid()` + `compute_status()`; test: bid after closure |
| New bid must improve on supplier's previous best; total > 0 | `bid_service.py`; tests: zero/invalid, non-improving |
| Immutable bid history; latest best per supplier | `models.Bid` (append-only); `GET /api/rfqs/<id>/bids` |
| Multiple suppliers; demo supplier selector | `bid.html` dropdown + `POST /api/suppliers`; seeded suppliers in `backend/seed.py` |

## C. Ranking System
| Requirement | Where |
|---|---|
| L1 lowest, then L2/L3…; immediate update; tie-break by submission time | `auction_service.get_rankings()`; `detail.html` rankings table; tests: ranking updates, tie-break |

## D. Extension Engine
| Requirement | Where |
|---|---|
| Separate reusable service; X/Y/forced-close config per RFQ | `backend/app/services/auction_service.py` `evaluate_extension()` |
| `new_close = min(current_close + Y, forced_close)`; only inside window | `evaluate_extension()`; tests: BID_RECEIVED, ANY_RANK_CHANGE, L1_RANK_CHANGE, no-extension-outside-window, capped-at-forced-close |
| Extension + activity log per extension (RFQ, prev/new close, duration, trigger, reason, bid ID, timestamp) | `models.AuctionExtension`, `models.ActivityLog`; `detail.html` timeline |
| No duplicate processing per bid; transactional | `bids.extension_processed` flag; single `db.session.commit()` in `place_bid()` |

## E. Forced Close
| Requirement | Where |
|---|---|
| Forced > initial close; never exceeded; CLOSED vs FORCE_CLOSED; server time authoritative; UTC | `api.py` validation; `compute_status()`; `docs/ASSUMPTIONS.md`; tests: CLOSED, FORCE_CLOSED |

## Pages & Features
| Requirement | Where |
|---|---|
| Listing: name, ref, lowest bid, current/forced close, status, search, filter, refresh, View Details, Create | `frontend/templates/index.html` |
| Details: overview, config, countdown, lowest bid, counts, rankings, bid history, activity timeline | `frontend/templates/detail.html` |
| Bid submission page | `frontend/templates/bid.html` |
| Database: rfqs, suppliers, bids, auction_extensions, auction_activity_logs | `backend/app/models/models.py`; `docs/DATABASE_SCHEMA.md` |
| REST API (all listed endpoints) | `backend/app/routes/api.py`; `docs/API_DOCUMENTATION.md` |
| Tests (16 required cases, 19 written) | `backend/tests/test_auction.py` |
| HLD with Mermaid architecture + sequence diagrams | `docs/HLD.md` |
| Database schema doc with Mermaid ER diagram | `docs/DATABASE_SCHEMA.md` |
| README with setup/run/test/demo instructions | `README.md` |
| Assumptions & limitations | `docs/ASSUMPTIONS.md` |
| Sample data (5 RFQs, 6 suppliers, all statuses, one RFQ with a recorded extension) | `backend/seed.py` |
| Startup scripts | `run.sh`, `run.bat` |
