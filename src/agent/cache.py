"""
cache.py â€” SHA-256 file-based analysis cache.

Cost impact:
  â€¢ A cache HIT costs $0.00 in Gemini API fees and 0 seconds of upload wait.
  â€¢ Cache is keyed by video content hash â€” survives file renames.
  â€¢ Cache file is a simple JSON dict stored on disk (no external DB needed).
"""

import hashlib
import json
import os
from typing import Optional

from . import config


class AnalysisCache:
    def __init__(self, cache_dir: str = config.CACHE_DIR):
        self.cache_dir = cache_dir
        self.cache_path = os.path.join(cache_dir, "analysis_cache.json")
        os.makedirs(cache_dir, exist_ok=True)
        self._data: dict = self._load()

    # â”€â”€ Public API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def get(self, video_path: str) -> Optional[dict]:
        """Return cached analysis dict if the video was seen before, else None."""
        key = self._hash(video_path)
        return self._data.get(key)

    def set(self, video_path: str, analysis: dict) -> None:
        """Persist an analysis result keyed by the video's content hash."""
        key = self._hash(video_path)
        self._data[key] = analysis
        self._save()

    # â”€â”€ Internals â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    @staticmethod
    def _hash(video_path: str) -> str:
        """SHA-256 of the first 1 MB of the file â€” fast and collision-resistant."""
        sha = hashlib.sha256()
        with open(video_path, "rb") as f:
            sha.update(f.read(1_048_576))   # 1 MB sample â€” plenty for uniqueness
        return sha.hexdigest()

    def _load(self) -> dict:
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save(self) -> None:
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)
