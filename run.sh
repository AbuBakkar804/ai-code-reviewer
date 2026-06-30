#!/usr/bin/env bash
# =====================================================================
# Convenience launcher: starts the FastAPI backend, then Streamlit.
# Usage:  bash run.sh
# Stop everything with Ctrl+C.
# =====================================================================
set -e

# Start the backend in the background.
echo "Starting backend on http://127.0.0.1:8000 ..."
uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

# Make sure the backend is stopped when this script exits.
trap "echo 'Stopping backend...'; kill $BACKEND_PID 2>/dev/null || true" EXIT

# Give the backend a moment to come up.
sleep 2

# Start the Streamlit frontend in the foreground.
echo "Starting frontend ..."
streamlit run app.py
