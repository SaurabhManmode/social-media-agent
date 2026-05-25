"""
run_web.py — One-command launcher for the Instagram Agent web UI.

Usage:
    python run_web.py
    python run_web.py --port 8080

Then open: http://localhost:5000
"""

import os
import sys
import argparse

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.web.app import app

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Instagram Agent Web UI")
    parser.add_argument("--port", type=int, default=5000, help="Port to run on (default: 5000)")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind to (default: 127.0.0.1)")
    parser.add_argument("--debug", action="store_true", help="Enable Flask debug mode")
    args = parser.parse_args()

    print(f"\n  Instagram Agent UI")
    print(f"  Running at: http://{args.host}:{args.port}")
    print(f"  Press CTRL+C to stop\n")
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
