# Database Schema — British Auction RFQ System

SQLite via Flask-SQLAlchemy. All money is `Numeric(12,2)` (exact decimals).
All timestamps are naive UTC datetimes; server time is authoritative.

## ER Diagram
```mermaid
erDiagram
    RFQS ||--o{ BIDS : receives
    SUPPLIERS ||--o{ BIDS : submits
    RFQS ||--o{ AUCTION_EXTENSIONS : has
    RFQS ||--o{ AUCTION_ACTIVITY_LOGS : has
    BIDS ||--o{ AUCTION_EXTENSIONS : triggers
    BIDS ||--o{ AUCTION_ACTIVITY_LOGS : causes
    RFQS {
        int id PK
        string name
        string reference_id UK
        datetime bid_start
        datetime bid_close
        datetime original_bid_close
        datetime forced_close
        date pickup_date
        bool british_auction_enabled
        int trigger_window_minutes
        int extension_duration_minutes
        string trigger_type
        datetime created_at
        datetime updated_at
    }
    SUPPLIERS {
        int id PK
        string name UK
        string contact_email
        datetime created_at
    }
    BIDS {
        int id PK
        int rfq_id FK
        int supplier_id FK
        decimal freight_charges
        decimal origin_charges
        decimal destination_charges
        decimal total_bid
        string transit_time
        string validity
        bool extension_processed
        datetime created_at
    }
    AUCTION_EXTENSIONS {
        int id PK
        int rfq_id FK
        int bid_id FK
        datetime previous_close
        datetime new_close
        int extension_minutes
        string trigger_type
        string reason
        datetime created_at
    }
    AUCTION_ACTIVITY_LOGS {
        int id PK
        int rfq_id FK
        int bid_id FK
        string event_type
        string message
        datetime created_at
    }
```

## Tables

### 1. `rfqs`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| name | VARCHAR(200) NOT NULL | RFQ name |
| reference_id | VARCHAR(100) NOT NULL, UNIQUE, indexed | Buyer reference |
| bid_start | DATETIME NOT NULL | Auction start (UTC) |
| bid_close | DATETIME NOT NULL | **Current** close — moves on extension |
| original_bid_close | DATETIME NOT NULL | Close as created, for audit |
| forced_close | DATETIME NOT NULL | Absolute deadline; `> bid_close` |
| pickup_date | DATE NOT NULL | Pickup / service date |
| british_auction_enabled | BOOLEAN NOT NULL, default TRUE | |
| trigger_window_minutes | INTEGER NOT NULL, default 10 | X |
| extension_duration_minutes | INTEGER NOT NULL, default 5 | Y |
| trigger_type | VARCHAR(30) NOT NULL | BID_RECEIVED / ANY_RANK_CHANGE / L1_RANK_CHANGE |
| created_at / updated_at | DATETIME NOT NULL | |

### 2. `suppliers`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| name | VARCHAR(200) NOT NULL, UNIQUE | Demo supplier accounts |
| contact_email | VARCHAR(200) | Optional |
| created_at | DATETIME NOT NULL | |

### 3. `bids` — immutable history, one row per submitted bid
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| rfq_id | INTEGER FK → rfqs.id, indexed | |
| supplier_id | INTEGER FK → suppliers.id, indexed | |
| freight_charges / origin_charges / destination_charges | NUMERIC(12,2) NOT NULL | Each ≥ 0 |
| total_bid | NUMERIC(12,2) NOT NULL, indexed | Sum of the three charges |
| transit_time | VARCHAR(100) | e.g. "2 days" |
| validity | VARCHAR(100) | e.g. "Valid 7 days" |
| extension_processed | BOOLEAN NOT NULL, default FALSE | Idempotency flag for the extension engine |
| created_at | DATETIME NOT NULL, indexed | Submission time; tie-breaker for equal bids |

Composite index: `(rfq_id, supplier_id, created_at)` — fast best-bid lookup.

### 4. `auction_extensions`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| rfq_id | INTEGER FK → rfqs.id, indexed | |
| bid_id | INTEGER FK → bids.id, nullable | Triggering bid |
| previous_close / new_close | DATETIME NOT NULL | `new_close = min(previous_close + Y, forced_close)` |
| extension_minutes | INTEGER NOT NULL | Y as applied |
| trigger_type | VARCHAR(30) NOT NULL | |
| reason | VARCHAR(500) | Human-readable reason |
| created_at | DATETIME NOT NULL | |

### 5. `auction_activity_logs`
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| rfq_id | INTEGER FK → rfqs.id, indexed | |
| bid_id | INTEGER FK → bids.id, nullable | |
| event_type | VARCHAR(50) NOT NULL, indexed | RFQ_CREATED, AUCTION_STARTED, BID_SUBMITTED, RANK_CHANGE, L1_CHANGE, AUCTION_EXTENDED, AUCTION_CLOSED, AUCTION_FORCE_CLOSED |
| message | VARCHAR(500) NOT NULL | |
| created_at | DATETIME NOT NULL, indexed | |

## Design Notes
- **Bids are append-only**: rankings are derived from the best bid per
  supplier, so history is never lost and rankings are never hardcoded.
- **Current vs original close**: `bid_close` mutates on extension;
  `original_bid_close` preserves the as-created value for audit.
- **Extension idempotency**: `bids.extension_processed` guarantees a bid is
  evaluated by the engine at most once, even under retries.
- **Status is derived, not stored**: computed from `bid_start`, `bid_close`,
  `forced_close` and server time on every read, so it can never go stale.
- Extension and activity rows survive after an auction closes (no cascade
  delete from RFQ is exercised by the app; FK cascades exist only for cleanup).
