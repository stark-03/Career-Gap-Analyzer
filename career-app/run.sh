#!/usr/bin/env bash
# Career Gap Analyzer — Setup & Run
# Usage: bash run.sh

set -e

echo "══════════════════════════════════════════════"
echo "  Career Gap Analyzer — Setup"
echo "══════════════════════════════════════════════"

# Install dependencies
echo ""
echo "→ Installing Python dependencies..."
pip install --upgrade pip setuptools wheel 2>/dev/null || pip3 install --upgrade pip setuptools wheel 2>/dev/null
pip install -r requirements.txt 2>/dev/null || pip3 install -r requirements.txt 2>/dev/null

echo ""
echo "→ Dependencies installed successfully!"
echo ""
echo "══════════════════════════════════════════════"
echo "  Starting server on http://localhost:8000"
echo "══════════════════════════════════════════════"
echo ""
echo "  Open http://localhost:8000 in your browser"
echo "  Press Ctrl+C to stop"
echo ""

python3 server.py || python server.py
