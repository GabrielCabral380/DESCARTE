#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "========================================"
echo " DESCARTE WEB ENTERPRISE FULL - START"
echo "========================================"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
mkdir -p data uploads LAUDOS_GOOGLE_DRIVE credentials
python app.py
