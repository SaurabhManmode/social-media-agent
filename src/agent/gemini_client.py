"""
gemini_client.py â€” Singleton Gemini client with retry + exponential backoff.

Design decisions (cost angle):
  â€¢ ONE client instance for the entire run â€” avoids repeated auth round-trips.
  â€¢ Retry with backoff prevents a transient 429/503 from wasting a full run.
  â€¢ Callers never import `google.genai` directly â€” all SDK calls go through here,
    making it easy to swap models or add cost-tracking in one place.
"""

import time
from typing import Any

from google import genai
from google.genai import types

from . import config

# â”€â”€ Singleton â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
_client_instance: genai.Client | None = None


def get_client(api_key: str) -> genai.Client:
    """Return (or create) the single shared Gemini client for this process."""
    global _client_instance
    if _client_instance is None:
        _client_instance = genai.Client(api_key=api_key)
    return _client_instance


# â”€â”€ Retry wrappers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def upload_with_retry(client: genai.Client, file_path: str) -> Any:
    """
    Upload a file to the Gemini Files API with exponential backoff.
    Retries on any exception up to config.GEMINI_RETRY_ATTEMPTS times.
    """
    delay = config.GEMINI_RETRY_BACKOFF_S
    last_exc: Exception | None = None

    for attempt in range(1, config.GEMINI_RETRY_ATTEMPTS + 1):
        try:
            uploaded = client.files.upload(file=file_path)
            # Poll until ACTIVE or FAILED
            while uploaded.state.name == "PROCESSING":
                time.sleep(2)
                uploaded = client.files.get(name=uploaded.name)
            if uploaded.state.name == "FAILED":
                raise RuntimeError("Gemini file processing failed.")
            return uploaded
        except Exception as exc:
            last_exc = exc
            if attempt < config.GEMINI_RETRY_ATTEMPTS:
                print(f"  [Gemini upload] Attempt {attempt} failed: {exc}. "
                      f"Retrying in {delay:.0f}sâ€¦")
                time.sleep(delay)
                delay *= 2
            else:
                print(f"  [Gemini upload] All {config.GEMINI_RETRY_ATTEMPTS} "
                      f"attempts failed.")

    raise RuntimeError(f"Upload failed after retries: {last_exc}") from last_exc


def generate_with_retry(
    client: genai.Client,
    model: str,
    contents: list,
    generation_config: types.GenerateContentConfig | None = None,
) -> Any:
    """
    Call generate_content with exponential backoff on transient errors.
    """
    delay = config.GEMINI_RETRY_BACKOFF_S
    last_exc: Exception | None = None

    for attempt in range(1, config.GEMINI_RETRY_ATTEMPTS + 1):
        try:
            kwargs: dict = {"model": model, "contents": contents}
            if generation_config:
                kwargs["config"] = generation_config
            return client.models.generate_content(**kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt < config.GEMINI_RETRY_ATTEMPTS:
                print(f"  [Gemini generate] Attempt {attempt} failed: {exc}. "
                      f"Retrying in {delay:.0f}sâ€¦")
                time.sleep(delay)
                delay *= 2
            else:
                print(f"  [Gemini generate] All {config.GEMINI_RETRY_ATTEMPTS} "
                      f"attempts failed.")

    raise RuntimeError(f"Generate failed after retries: {last_exc}") from last_exc
