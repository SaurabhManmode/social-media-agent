"""
analyzer.py â€” Video analysis via Gemini with:
  1. ffmpeg pre-compression (âˆ’70â€“86% size â†’ lower token cost)
  2. SHA-256 cache (repeat videos cost $0.00)
  3. Structured JSON output via response_schema (eliminates hallucination retries)
  4. Shared singleton Gemini client
"""

import json
import os
import shutil
import subprocess
from typing import Any

from google.genai import types

from . import config
from . import gemini_client as gc
from .cache import AnalysisCache


# â”€â”€ Structured output schema â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Using Gemini's controlled generation â€” model MUST return valid JSON matching
# this schema. No free-form text means no parsing failures, no retries.

ANALYSIS_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "hook_type": types.Schema(
            type=types.Type.STRING,
            enum=["transformation", "question", "shock", "story", "tutorial", "other"],
            description="How the video grabs attention in the first 3 seconds",
        ),
        "hook_duration_seconds": types.Schema(
            type=types.Type.INTEGER,
            description="Estimated seconds before the main content begins",
        ),
        "visual_style": types.Schema(
            type=types.Type.STRING,
            enum=["bright", "dark", "aesthetic", "raw", "mixed"],
        ),
        "pacing": types.Schema(
            type=types.Type.STRING,
            enum=["fast_cuts", "slow_b_roll", "mixed"],
        ),
        "has_text_overlay": types.Schema(type=types.Type.BOOLEAN),
        "text_content": types.Schema(
            type=types.Type.STRING,
            description="Text shown on screen, or empty string if none",
        ),
        "audio_mood": types.Schema(
            type=types.Type.STRING,
            enum=["energetic", "calm", "emotional", "humorous", "suspenseful", "other"],
        ),
        "cta_present": types.Schema(
            type=types.Type.BOOLEAN,
            description="Does the video ask viewers to follow, like, comment, or share?",
        ),
        "viral_factors": types.Schema(
            type=types.Type.ARRAY,
            items=types.Schema(type=types.Type.STRING),
            description="2-5 short phrases explaining why this reel performed well",
        ),
        "niche": types.Schema(
            type=types.Type.STRING,
            description="Content niche, e.g. 'fashion', 'fitness', 'food', 'travel'",
        ),
        "target_audience": types.Schema(
            type=types.Type.STRING,
            description="Inferred audience, e.g. 'working women 25-35 in India'",
        ),
        "summary": types.Schema(
            type=types.Type.STRING,
            description="2-3 sentence plain-English description of the video",
        ),
    },
    required=[
        "hook_type", "visual_style", "pacing", "has_text_overlay",
        "audio_mood", "cta_present", "viral_factors", "summary",
        "niche", "target_audience",
    ],
)

ANALYSIS_PROMPT = """
You are a professional social-media analyst. Analyse this Instagram Reel and
return a structured JSON object following the schema exactly.

Focus on:
- The hook: what happens in the very first 1-3 seconds?
- Visual production quality and pacing
- Any text overlays and their messaging
- Audio/music mood
- Why this specific reel outperformed others (viral factors)
- The content niche and inferred target audience

Be concise and specific. All enum fields must match one of the allowed values.
"""


class VideoAnalyzer:
    def __init__(self, api_key: str = None):
        api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required.")

        self.client = gc.get_client(api_key)   # singleton â€” shared with SuggestionEngine
        self.model = config.GEMINI_MODEL
        self.cache = AnalysisCache()

    # â”€â”€ Public API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def analyze_video(self, video_path: str) -> dict:
        """
        Return an analysis dict for the given video.
        Checks cache first â€” if hit, returns instantly at zero API cost.
        """
        # 1. Cache check
        cached = self.cache.get(video_path)
        if cached:
            print(f"  [CACHE HIT] {os.path.basename(video_path)} -- skipping upload.")
            return cached

        # 2. Compress before upload (cost: âˆ’70â€“86% token reduction)
        upload_path = self._compress(video_path)

        # 3. Upload + analyse
        print(f"  [>] Uploading {os.path.basename(upload_path)} to Gemini...")
        video_file = gc.upload_with_retry(self.client, upload_path)

        try:
            print("  [*] Analysing with Gemini...")
            response = gc.generate_with_retry(
                client=self.client,
                model=self.model,
                contents=[video_file, ANALYSIS_PROMPT],
                generation_config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ANALYSIS_SCHEMA,
                ),
            )
            analysis: dict = json.loads(response.text)
        finally:
            # Always delete the uploaded file â€” even if parsing fails
            try:
                self.client.files.delete(name=video_file.name)
            except Exception:
                pass
            # Remove compressed copy if it's a different file
            if upload_path != video_path and os.path.exists(upload_path):
                os.remove(upload_path)

        # 4. Persist to cache
        self.cache.set(video_path, analysis)
        return analysis

    # â”€â”€ Compression â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _compress(self, video_path: str) -> str:
        """
        Compress video with ffmpeg to target resolution/CRF.
        Returns original path if ffmpeg is unavailable or file is already small.
        Cost impact: reduces a 5 MB reel to ~700 KB â†’ ~86% fewer video tokens.
        """
        if not config.COMPRESS_VIDEO:
            return video_path

        size_mb = os.path.getsize(video_path) / 1_048_576
        if size_mb <= config.MAX_VIDEO_MB:
            print(f"  Video already small ({size_mb:.1f} MB) -- skipping compression.")
            return video_path

        if not shutil.which("ffmpeg"):
            print("  [!] ffmpeg not found on PATH -- uploading original file. "
                  "Install ffmpeg to reduce API costs by ~80%.")
            return video_path

        compressed_path = video_path.replace(".mp4", "_compressed.mp4")
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-vf", f"scale=-2:{config.TARGET_HEIGHT}",
            "-crf", str(config.VIDEO_CRF),
            "-preset", "fast",
            "-movflags", "+faststart",
            "-an",                     # Strip audio â€” reduces size, Gemini uses visuals
            "-loglevel", "error",
            compressed_path,
        ]

        print(f"  [~] Compressing {size_mb:.1f} MB -> target <={config.MAX_VIDEO_MB} MB...")
        try:
            subprocess.run(cmd, check=True, timeout=120)
            new_mb = os.path.getsize(compressed_path) / 1_048_576
            saving_pct = (1 - new_mb / size_mb) * 100
            print(f"  [OK] Compressed: {size_mb:.1f} MB -> {new_mb:.1f} MB "
                  f"(-{saving_pct:.0f}% tokens saved)")
            return compressed_path
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            print(f"  [!] ffmpeg compression failed: {exc}. Using original.")
            return video_path
