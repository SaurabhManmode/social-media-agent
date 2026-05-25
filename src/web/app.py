"""
app.py — Flask web server for the Instagram Agent UI.

Run from the project root:
  python -m src.web.app
  OR:
  python run_web.py

Routes:
  GET  /                     -> index.html (single-page app)
  POST /api/analyze          -> start analysis job, return job_id
  GET  /api/stream/<job_id>  -> SSE stream of real-time progress events
"""

import io
import json
import os
import queue
import sys
import threading
import uuid

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request, stream_with_context

load_dotenv()

# ── Path fix: project root must be on sys.path for src.agent imports ──
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# Force UTF-8 for Windows console
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Flask: templates live in src/web/templates/
app = Flask(__name__, template_folder="templates")

# ── In-memory job store ───────────────────────────────────────────────────────
_jobs: dict = {}    # job_id -> {"status": str, "result": dict|None}
_queues: dict = {}  # job_id -> queue.Queue


def _emit(q: queue.Queue, event_type: str, **data):
    """Push a structured SSE event onto the queue."""
    q.put({"type": event_type, **data})


def run_pipeline(job_id: str, username: str, top_n: int):
    """
    Background thread: run the full 5-step analysis pipeline
    and stream progress events to the SSE queue.
    """
    q = _queues[job_id]
    _jobs[job_id]["status"] = "running"

    from src.agent.scraper import InstagramScraper
    from src.agent.analyzer import VideoAnalyzer
    from src.agent.suggestion_engine import SuggestionEngine

    gemini_key = os.environ.get("GEMINI_API_KEY")

    try:
        # ── STEP 1: Scrape ────────────────────────────────────────────────
        _emit(q, "step", step=1, status="running",
              detail="Fetching all posts from profile (no limit)...")
        scraper = InstagramScraper()
        df = scraper.get_profile_posts(username)   # no limit — full catalogue

        if df.empty:
            _emit(q, "error", message="No posts found. Check the username or Apify credits.")
            return

        total_reels = len(df)
        _emit(q, "step", step=1, status="done",
              detail=f"{total_reels} reels fetched from @{username}")

        # ── STEP 2: Rank ──────────────────────────────────────────────────
        _emit(q, "step", step=2, status="running",
              detail=f"Ranking {total_reels} reels by view count...")

        if df.empty:
            _emit(q, "error", message="No reels found. Check the username.")
            return

        reels_df = df.sort_values("views", ascending=False).copy()
        top_reels = reels_df.head(top_n)
        top_view  = int(top_reels.iloc[0]["views"])
        _emit(q, "step", step=2, status="done",
              detail=f"Top Reel: {top_view:,} views — selecting top {top_n}")

        # ── STEP 3: Download + Analyse ────────────────────────────────────
        _emit(q, "step", step=3, status="running", detail="Downloading and analysing Reels...")
        analyzer = VideoAnalyzer(api_key=gemini_key)
        reels_analysed = []
        cache_hits = 0

        for _, row in top_reels.iterrows():
            shortcode = row["shortcode"]
            views = int(row.get("views", 0))
            url = row.get("url", "#")
            video_url = row.get("video_url", "")

            video_path = scraper.download_post(shortcode, video_url)
            if not video_path or not os.path.exists(video_path):
                _emit(q, "log", message=f"Skipping {shortcode} — download failed")
                continue

            cached = analyzer.cache.get(video_path)
            if cached:
                cache_hits += 1

            try:
                analysis = analyzer.analyze_video(video_path)
                analysis["views"] = views
                reels_analysed.append({
                    "shortcode": shortcode,
                    "views": views,
                    "url": url,
                    "analysis": analysis,
                })
            except Exception as exc:
                _emit(q, "log", message=f"Analysis failed for {shortcode}: {exc}")

        if not reels_analysed:
            _emit(q, "error", message="Failed to analyse any Reels. Check your API keys.")
            return

        cache_note = f" ({cache_hits} from cache — $0.00)" if cache_hits else ""
        _emit(q, "step", step=3, status="done",
              detail=f"{len(reels_analysed)} reel(s) analysed{cache_note}")

        # ── STEP 4: Generate scripts ──────────────────────────────────────
        _emit(q, "step", step=4, status="running", detail="Generating 7 viral scripts...")
        engine = SuggestionEngine(api_key=gemini_key)
        suggestions = engine.generate_suggestions([r["analysis"] for r in reels_analysed])
        scripts = suggestions.get("scripts", [])
        _emit(q, "step", step=4, status="done",
              detail=f"{len(scripts)} scripts ready")

        # ── STEP 5: Cleanup ───────────────────────────────────────────────
        _emit(q, "step", step=5, status="running", detail="Cleaning up downloads...")
        scraper.cleanup_downloads()
        _emit(q, "step", step=5, status="done", detail="All done!")

        # ── Result ────────────────────────────────────────────────────────
        result = {
            "username":       username,
            "total_reels":    total_reels,   # all reels fetched from profile
            "reels_analysed": reels_analysed,
            "suggestions":    suggestions,
            "cache_hits":     cache_hits,
        }
        _jobs[job_id]["result"] = result
        _emit(q, "result", data=result)

    except Exception as exc:
        _emit(q, "error", message=str(exc))
    finally:
        _jobs[job_id]["status"] = "done"
        _queues[job_id].put(None)   # sentinel — signals end of stream


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
def start_analysis():
    body = request.get_json(force=True)
    username = body.get("username", "").strip().lstrip("@")

    if not username:
        return jsonify({"error": "Username is required"}), 400

    # Settings are owned by config.py — not the frontend
    from src.agent import config as agent_config
    top_n = agent_config.TOP_N_REELS

    job_id = str(uuid.uuid4())
    _jobs[job_id] = {"status": "pending", "result": None}
    _queues[job_id] = queue.Queue()

    t = threading.Thread(
        target=run_pipeline,
        args=(job_id, username, top_n),
        daemon=True,
    )
    t.start()
    return jsonify({"job_id": job_id})


@app.route("/api/stream/<job_id>")
def stream(job_id):
    if job_id not in _queues:
        return jsonify({"error": "Job not found"}), 404

    def generate():
        q = _queues[job_id]
        while True:
            event = q.get()
            if event is None:
                break
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    print("Starting Instagram Agent UI at http://localhost:5000")
    print("Open your browser at: http://localhost:5000")
    app.run(debug=False, port=5000, threaded=True)
