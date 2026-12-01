#!/usr/bin/env bash
# Run the British Auction RFQ app (Linux/macOS).
set -e
cd "$(dirname "$0")"
python3 -m venv .venv 2>/dev/null || true
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt
cd backend
python3 seed.py
python3 run.py
