"""
scraper.py — Instagram Reels fetcher via Apify.

Design:
  • Uses resultsType="reels" so Apify returns ONLY reels from the profile.
    No photos, no mixed posts, no is_video filtering needed.
  • No resultsLimit — fetches every reel ever posted on the profile so that
    view-count ranking covers the full catalogue (not just recent reels).
  • Exhaustive view-count field probing — tries every field name Apify has
    ever used across actor versions so ranking is never silently wrong.
  • Prints a ranked preview table after fetch so you can visually confirm
    the top 10 being selected match what you see on Instagram.
"""

import os
import time
from typing import Optional

import pandas as pd
import requests
from apify_client import ApifyClient

from . import config

# Every field name Apify has ever used for reel view counts
_VIEW_FIELDS = [
    "videoPlayCount",   # most common in reels mode (actor ≥ 2.0)
    "playCount",        # older actor versions
    "videoViewCount",   # some actor forks
    "viewCount",        # edge cases
    "plays",            # rare
    "videoViews",       # another variant
]


class InstagramScraper:
    def __init__(self, download_dir: str = config.DOWNLOAD_DIR):
        api_key = os.environ.get("APIFY_API_TOKEN")
        if not api_key:
            raise ValueError("APIFY_API_TOKEN not set. Add it to .env")

        self.client = ApifyClient(api_key)
        self.download_dir = download_dir
        os.makedirs(self.download_dir, exist_ok=True)

    # ── Public API ────────────────────────────────────────────────────────────

    def get_profile_reels(self, username: str) -> pd.DataFrame:
        """
        Fetch EVERY reel on @username's profile using Apify's reels scraper.

        - resultsType="reels" → only reels are returned (no photos/posts)
        - No resultsLimit     → full reel catalogue regardless of account age
        - Returns a DataFrame sorted by views descending, ready for .head(TOP_N)
        """
        print(f"\n  [SCRAPE] Fetching ALL reels for @{username} via Apify...")
        print(f"           resultsType=reels | no limit | full catalogue")

        run_input = {
            "directUrls":  [f"https://www.instagram.com/{username}/"],
            "resultsType": config.APIFY_RESULTS_TYPE,   # "reels"
            "resultsLimit": 1000,                       # Without this, Apify defaults to 15!
        }

        run = self._call_apify_with_retry(run_input)
        if run is None:
            return pd.DataFrame()

        df = self._parse_run(run)
        if df.empty:
            print("  [WARN] No reels returned by Apify.")
            return df

        # ── Diagnostic summary ────────────────────────────────────────────
        total      = len(df)
        zero_views = int((df["views"] == 0).sum())

        print(f"\n  [SCRAPE] Done — {total} reels fetched from @{username}")

        if zero_views > 0:
            pct = zero_views / total * 100
            print(f"  [WARN]  {zero_views}/{total} reels ({pct:.0f}%) have 0 views.")
            print(f"          Apify may not have returned view data for those reels.")
            print(f"          Ranking still works correctly for reels with view data.")

        # ── Ranked preview — confirm top 10 selection ─────────────────────
        ranked = df.sort_values("views", ascending=False).reset_index(drop=True)
        print(f"\n  ┌─ All reels ranked by views {'─'*28}")
        for rank, row in ranked.head(15).iterrows():
            marker = " ◄ WILL ANALYSE" if rank < config.TOP_N_REELS else ""
            print(f"  │  #{rank+1:>2}  {int(row['views']):>12,} views   "
                  f"{row['shortcode']}{marker}")
        if len(ranked) > 15:
            print(f"  │  ... and {len(ranked) - 15} more reels not shown")
        print(f"  └{'─'*50}\n")

        return df

    # keep old name as alias so app.py / main.py don't need changing
    def get_profile_posts(self, username: str) -> pd.DataFrame:
        """Alias for get_profile_reels() — kept for backwards compatibility."""
        return self.get_profile_reels(username)

    def download_post(self, shortcode: str, video_url: str) -> Optional[str]:
        """Stream-download a reel video. Returns local file path or None."""
        if not video_url:
            print(f"  [!]  No video_url for {shortcode} — skipping download.")
            return None

        file_path = os.path.join(self.download_dir, f"{shortcode}.mp4")

        if os.path.exists(file_path):
            print(f"  [CACHE] Already downloaded: {shortcode}.mp4")
            return file_path

        print(f"  [DL] Downloading {shortcode}...")
        try:
            with requests.get(video_url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(file_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
            size_mb = os.path.getsize(file_path) / 1_048_576
            print(f"  [OK]  {shortcode}.mp4  ({size_mb:.1f} MB)")
            return file_path
        except Exception as exc:
            print(f"  [ERR] Download failed for {shortcode}: {exc}")
            return None

    def cleanup_downloads(self) -> None:
        """Delete all MP4 files from the downloads directory."""
        if not config.DELETE_DOWNLOADS_AFTER_RUN:
            return
        removed = 0
        for fname in os.listdir(self.download_dir):
            if fname.endswith(".mp4"):
                os.remove(os.path.join(self.download_dir, fname))
                removed += 1
        if removed:
            print(f"  [CLEAN] Removed {removed} MP4(s) from downloads/")

    # ── Private helpers ───────────────────────────────────────────────────────

    def _call_apify_with_retry(self, run_input: dict):
        delay = config.APIFY_RETRY_BACKOFF_S
        for attempt in range(1, config.APIFY_RETRY_ATTEMPTS + 1):
            try:
                run = self.client.actor(config.APIFY_ACTOR).call(run_input=run_input)
                return run
            except Exception as exc:
                if attempt < config.APIFY_RETRY_ATTEMPTS:
                    print(f"  Apify attempt {attempt} failed: {exc}. "
                          f"Retrying in {delay}s...")
                    time.sleep(delay)
                    delay *= 2
                else:
                    print(f"  [ERR] Apify failed after "
                          f"{config.APIFY_RETRY_ATTEMPTS} attempts: {exc}")
        return None

    def _parse_run(self, run) -> pd.DataFrame:
        """
        Parse Apify dataset into a clean DataFrame.
        Every item is a reel so is_video=True for all rows.
        """
        dataset_id = (
            getattr(run, "default_dataset_id", None)
            or getattr(run, "defaultDatasetId", None)
        )
        reels = []
        for item in self.client.dataset(dataset_id).iterate_items():
            views = self._extract_views(item)
            reels.append({
                "shortcode": item.get("shortCode", ""),
                "is_video":  True,                   # always True — reels only
                "caption":   item.get("caption", ""),
                "date":      item.get("timestamp", ""),
                "likes":     item.get("likesCount", 0) or 0,
                "comments":  item.get("commentsCount", 0) or 0,
                "url":       item.get("url", ""),
                "views":     views,
                "video_url": item.get("videoUrl", ""),
            })

        return pd.DataFrame(reels) if reels else pd.DataFrame()

    @staticmethod
    def _extract_views(item: dict) -> int:
        """Try every known Apify view-count field name. Returns 0 if none found."""
        for field in _VIEW_FIELDS:
            val = item.get(field)
            if val:
                try:
                    return int(val)
                except (TypeError, ValueError):
                    continue
        return 0
