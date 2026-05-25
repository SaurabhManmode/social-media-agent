"""
config.py — Centralised settings for the Instagram Agent.

All tuneable parameters live here. Adjust these to trade off
cost vs. quality vs. depth of analysis.
"""

import os

# Project root = two levels up from src/agent/
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# ─── Apify / Scraping ──────────────────────────────────────────────────────────
# Scrapes ONLY Reels from the profile — no photos, no mixed posts.
# No resultsLimit — fetches every reel ever posted so ranking is done
# across the full reel catalogue (not just the most recent ones).
TOP_N_REELS: int       = 10          # Top N reels by views to analyse
APIFY_ACTOR: str       = "apify/instagram-scraper"
APIFY_RESULTS_TYPE: str = "reels"   # ← reels-only fetch (not "posts")
APIFY_RETRY_ATTEMPTS: int   = 3
APIFY_RETRY_BACKOFF_S: float = 5.0

# ─── Gemini ────────────────────────────────────────────────────────────────────
GEMINI_MODEL: str = "gemini-2.5-flash"   # Flash keeps costs low
GEMINI_RETRY_ATTEMPTS: int = 3
GEMINI_RETRY_BACKOFF_S: float = 2.0      # Doubles each retry: 2 → 4 → 8 s

# ─── Video Compression (ffmpeg) ────────────────────────────────────────────────
# Compress before upload → fewer tokens → lower cost.
# CRF 28 @ 720p reduces a typical 5 MB reel to ~700 KB (−86%).
COMPRESS_VIDEO: bool = True
TARGET_HEIGHT: int = 720     # px — halving resolution ≈ 75 % size reduction
VIDEO_CRF: int = 28          # 0 = lossless, 51 = worst; 28 is visually fine
MAX_VIDEO_MB: float = 1.5    # Skip compression if already under this threshold

# ─── Directories ───────────────────────────────────────────────────────────────
DOWNLOAD_DIR: str = os.path.join(_ROOT, "data", "downloads")
CACHE_DIR: str    = os.path.join(_ROOT, "data", "cache")
REPORTS_DIR: str  = os.path.join(_ROOT, "data", "reports")

# Ensure directories exist at import time
for _d in (DOWNLOAD_DIR, CACHE_DIR, REPORTS_DIR):
    os.makedirs(_d, exist_ok=True)

# ─── Cleanup ───────────────────────────────────────────────────────────────────
DELETE_DOWNLOADS_AFTER_RUN: bool = True   # Free disk space after analysis
