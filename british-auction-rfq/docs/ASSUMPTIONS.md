# Assumptions and Limitations

## Assumptions
1. **Timezone**: All times are UTC. Datetimes are stored as naive UTC in
   SQLite; the frontend displays them as UTC. Server time is authoritative
   for status, ranking tie-breaks, and extensions.
2. **Demo suppliers, no real authentication**: Suppliers are chosen from a
   dropdown (seeded demo accounts, plus add-a-supplier). This is deliberate
   for a one-day MVP; real auth would be added before production use.
3. **Currency**: All amounts are INR (₹), two-decimal precision via
   `Numeric(12,2)`.
4. **No background scheduler**: Auction status and close/force-close events
   are derived from server time on every API read and on every bid. This is
   correct for an MVP — no status can go stale, because nothing reads a
   stored status. A scheduler would only be needed for push notifications.
5. **Strictly improving bids**: A supplier's new bid must be strictly lower
   than their own previous best. Equal bids are rejected (they are not an
   improvement). A supplier's first bid only needs total > 0.
6. **Ranking tie-break**: Equal best bids rank by earliest submission time.
7. **Extension window**: A qualifying event must occur at or after
   `current_close − X minutes` and before `current_close`. A bid exactly at
   the close is rejected (auction already closed).
8. **One extension per bid**: `bids.extension_processed` makes extension
   evaluation idempotent per bid.
9. **Single-process deployment**: SQLite + Flask dev server is appropriate
   for the assignment; concurrent writes are serialised by SQLite's lock
   and the bid + extension are committed in one transaction.

## Limitations
- No user accounts, roles, or permissions beyond the demo supplier selector.
- No email/SMS notifications when an auction extends or closes.
- No file attachments on RFQs; no multi-currency or tax handling.
- The Flask development server is used; for production, run behind a WSGI
  server (e.g. gunicorn) with a production database.
- The countdown on the details page polls every 10 seconds; sub-second
  precision is not required for this assignment.
- Seed data is demo data only and is wiped/recreated on each `seed.py` run.
