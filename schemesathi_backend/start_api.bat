@echo off
:: ─────────────────────────────────────────────────────────────────────────────
:: start_api.bat  – Start the SchemeSathi FastAPI server
:: ─────────────────────────────────────────────────────────────────────────────
cd /d "%~dp0"
python -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload --no-access-log
