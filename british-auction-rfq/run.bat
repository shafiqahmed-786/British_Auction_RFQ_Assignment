@echo off
REM Run the British Auction RFQ app (Windows).
cd /d %~dp0
python -m venv .venv 2>nul
call .venv\Scripts\activate
pip install -q -r requirements.txt
cd backend
python seed.py
python run.py
