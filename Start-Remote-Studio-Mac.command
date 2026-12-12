#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "============================================================"
echo "  Surya Burmese OCR - Lightweight Remote GPU Studio (Mac)"
echo "  Zero local AI RAM/CPU load - connects to Colab/Kaggle T4"
echo "============================================================"
if [ ! -x ".venv/bin/python" ]; then
    echo "[1/2] Creating lightweight Python virtual environment..."
    python3 -m venv .venv
    echo "[2/2] Installing lightweight GUI packages..."
    .venv/bin/python -m pip install -q --upgrade pip
    .venv/bin/python -m pip install -q -r requirements.txt
fi
echo "Starting Local Remote Studio on http://127.0.0.1:8766 ..."
exec .venv/bin/python -m app.server --port 8766
