"""
main.py — Instagram Agent Orchestrator

Architecture: Plain Python tool-dispatch loop (no framework dependencies).
Each step is a named "tool". The orchestrator calls them in sequence,
handles partial failures gracefully, and tracks cost/timing stats.

Pipeline:
  PLAN → scrape → rank → [compress+analyse]* → aggregate → suggest → report → cleanup
         ↑_________________partial failure recovery_______________________↑
"""

import argparse
import io
import os
import sys
import time
from dotenv import load_dotenv

# ── Path fix: ensure project root is importable from any working directory ──
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Force UTF-8 output on Windows (prevents cp1252 crash on Gemini's Unicode responses)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from src.agent.scraper import InstagramScraper
from src.agent.analyzer import VideoAnalyzer
from src.agent.suggestion_engine import SuggestionEngine
from src.agent.report_generator import ReportGenerator
import src.agent.config as config


# ─────────────────────────────────────────────────────────────────────────────
# Tool definitions — each is a pure function the orchestrator calls by name
# ─────────────────────────────────────────────────────────────────────────────

def tool_scrape(scraper: InstagramScraper, username: str):
    """Fetch ALL posts from Instagram via Apify (no limit — full profile catalogue)."""
    df = scraper.get_profile_posts(username)
    if df.empty:
        raise RuntimeError("Scrape returned no posts. Check username and Apify credits.")
    return df


def tool_rank(df, top_n: int):
    """Rank all reels by view count and return the top-N."""
    if df.empty:
        raise RuntimeError("No reels returned from scraper.")

    reels = df.sort_values("views", ascending=False).copy()

    print(f"\n  {'Rank':<5} {'Shortcode':<15} {'Views':>12} {'Likes':>7} {'Comments':>9}")
    print(f"  {'─'*5} {'─'*15} {'─'*12} {'─'*7} {'─'*9}")
    for i, (_, row) in enumerate(reels.head(top_n).iterrows(), 1):
        print(f"  {i:<5} {row['shortcode']:<15} {int(row['views']):>12,} "
              f"{int(row['likes']):>7,} {int(row['comments']):>9,}")
    print()

    return reels.head(top_n)


def tool_download_and_analyse(
    scraper: InstagramScraper,
    analyzer: VideoAnalyzer,
    top_reels,
) -> tuple[list[dict], dict]:
    """
    Download + compress + analyse each reel.
    Partial failures are tolerated — returns whatever was successfully analysed.
    Returns (reels_analysed, stats).
    """
    reels_analysed = []
    cache_hits = 0
    total_original_mb = 0.0
    total_compressed_mb = 0.0

    for _, row in top_reels.iterrows():
        shortcode = row["shortcode"]
        views     = int(row["views"])
        url       = row.get("url", "")
        video_url = row.get("video_url", "")

        print(f"\n─── Processing: {shortcode} ({views:,} views) ───")

        # Step 1: Download
        video_path = scraper.download_post(shortcode, video_url)
        if not video_path or not os.path.exists(video_path):
            print(f"  ✗ Skipping {shortcode} — download failed.")
            continue

        orig_mb = os.path.getsize(video_path) / 1_048_576
        total_original_mb += orig_mb

        # Step 2: Check cache before analysis
        cached_before = analyzer.cache.get(video_path)
        if cached_before:
            cache_hits += 1
            total_compressed_mb += orig_mb   # no compression was needed

        # Step 3: Analyse (cache-aware inside analyze_video)
        try:
            analysis = analyzer.analyze_video(video_path)
            reels_analysed.append({
                "shortcode": shortcode,
                "views":     views,
                "url":       url,
                "analysis":  analysis,
            })
        except Exception as exc:
            print(f"  ✗ Analysis failed for {shortcode}: {exc}. Continuing…")

    compression_saved_mb = max(0.0, total_original_mb - total_compressed_mb)
    stats = {
        "cache_hits":             cache_hits,
        "compression_saved_mb":   compression_saved_mb,
    }
    return reels_analysed, stats


def tool_suggest(engine: SuggestionEngine, analyses: list[dict]) -> dict:
    """Generate context-aware content ideas from the analysed reels."""
    analysis_dicts = [item["analysis"] for item in analyses]
    return engine.generate_suggestions(analysis_dicts)


def tool_report(
    username: str,
    all_posts_df,
    reels_analysed: list[dict],
    suggestions: dict,
    run_stats: dict,
) -> str:
    """Write the final Markdown report and return the file path."""
    generator = ReportGenerator()
    return generator.generate(
        username=username,
        all_posts_df=all_posts_df,
        reels_analysed=reels_analysed,
        suggestions=suggestions,
        run_stats=run_stats,
    )


# -----------------------------------------------------------------------------
# Agent orchestrator
# -----------------------------------------------------------------------------

def run_agent(username: str, top_n: int):
    start_time = time.time()
    print(f"\n{'='*55}")
    print(f"  [*] Instagram Agent -- @{username}")
    print(f"{'='*55}\n")

    # --- Validate environment ----------------------------------------------
    load_dotenv()
    gemini_key = os.environ.get("GEMINI_API_KEY")
    apify_token = os.environ.get("APIFY_API_TOKEN")
    errors = []
    if not gemini_key:
        errors.append("GEMINI_API_KEY not set in .env")
    if not apify_token:
        errors.append("APIFY_API_TOKEN not set in .env")
    if errors:
        for e in errors:
            print(f"  [ERR] {e}")
        sys.exit(1)

    # --- Initialise components ---------------------------------------------
    scraper  = InstagramScraper()
    analyzer = VideoAnalyzer(api_key=gemini_key)
    engine   = SuggestionEngine(api_key=gemini_key)

    run_stats: dict = {}

    # --- Tool 1: Scrape ----------------------------------------------------
    print("> STEP 1 -- Fetching ALL posts (full profile catalogue)...")
    try:
        all_posts_df = tool_scrape(scraper, username)
        print(f"  [OK] Fetched {len(all_posts_df)} posts "
              f"({all_posts_df['is_video'].sum()} Reels)")
    except RuntimeError as exc:
        print(f"  [ERR] {exc}")
        sys.exit(1)

    # -- Tool 2: Rank ----------------------------------------------------------
    print("\n> STEP 2 -- Ranking Reels...")
    try:
        top_reels = tool_rank(all_posts_df, top_n)
    except RuntimeError as exc:
        print(f"  [ERR] {exc}")
        sys.exit(1)

    # -- Tool 3: Download + Analyse --------------------------------------------
    print(f"\n> STEP 3 -- Downloading & Analysing top {len(top_reels)} Reel(s)...")
    reels_analysed, analysis_stats = tool_download_and_analyse(
        scraper, analyzer, top_reels
    )
    run_stats.update(analysis_stats)

    if not reels_analysed:
        print("  [ERR] No reels were successfully analysed. Exiting.")
        sys.exit(1)

    print(f"  [OK] Analysed {len(reels_analysed)} reel(s) "
          f"[{run_stats['cache_hits']} cache hit(s)]")

    # --- Tool 4: Suggest ---------------------------------------------------
    print("\n> STEP 4 -- Generating content suggestions...")
    suggestions = tool_suggest(engine, reels_analysed)
    print(f"  [OK] Generated {len(suggestions.get('ideas', []))} ideas "
          f"for niche: {suggestions.get('niche', 'N/A')}")

    # --- Tool 5: Report ----------------------------------------------------
    print("\n> STEP 5 -- Writing report...")
    elapsed = time.time() - start_time
    run_stats["elapsed_seconds"] = elapsed
    report_path = tool_report(username, all_posts_df, reels_analysed, suggestions, run_stats)
    print(f"  [OK] Report saved -> {report_path}")

    # --- Tool 6: Cleanup ---------------------------------------------------
    print("\n> STEP 6 -- Cleaning up downloads...")
    scraper.cleanup_downloads()

    # --- Done --------------------------------------------------------------
    print(f"\n{'='*55}")
    print(f"  [DONE] Done in {elapsed:.0f}s -- {run_stats['cache_hits']} API call(s) saved by cache")
    print(f"         Report: {report_path}")
    print(f"{'='*55}\n")


# -----------------------------------------------------------------------------
# CLI
# -----------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Instagram Viral Reel Analyser — powered by Gemini & Apify\n\n"
            "  Fetches ALL posts from the profile (no limit), then downloads\n"
            f"  & analyses the top {config.TOP_N_REELS} Reels by view count.\n"
            "  Settings are in src/agent/config.py."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("username", help="Instagram username (without @)")
    args = parser.parse_args()

    # Settings come from config.py — not from CLI flags
    run_agent(args.username, config.TOP_N_REELS)


if __name__ == "__main__":
    main()
