# Instagram Agent — Workflow Documentation

> **Version:** 2.0 | **Stack:** Python + Gemini 2.5 Flash + Apify

---

## Overview

The agent takes a single Instagram username as input and delivers a
**client-ready content script package** — fully automated, zero manual editing needed.

```
INPUT:  Instagram username (@drnikita_derm)
            |
            v
OUTPUT: Content Script Package (.md)
        ├── Viral Content Analysis (what worked + why)
        └── 7 Ready-to-Film Scripts (hook + scenes + shooting tips)
```

---

## Full Pipeline (6 Steps)

```
┌─────────────────────────────────────────────────────────────┐
│                    python main.py <username>                  │
└──────────────────────────┬──────────────────────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │  STEP 1 — SCRAPE                │
          │  scraper.py + Apify API         │
          │  Fetches last N posts           │
          │  Returns: DataFrame of posts    │
          └────────────────┬────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │  STEP 2 — RANK                  │
          │  main.py: tool_rank()           │
          │  Filters Reels, sorts by views  │
          │  Returns: Top N reels table     │
          └────────────────┬────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │  STEP 3 — DOWNLOAD + ANALYSE    │
          │  scraper.py → analyzer.py       │
          │                                 │
          │  For each top reel:             │
          │  1. Download MP4                │
          │  2. Check SHA-256 cache         │
          │     ├── HIT  → return instantly │
          │     └── MISS → compress (ffmpeg)│
          │               → upload Gemini  │
          │               → analyse (JSON) │
          │               → save to cache  │
          │  Returns: Structured analysis   │
          └────────────────┬────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │  STEP 4 — GENERATE SCRIPTS      │
          │  suggestion_engine.py           │
          │  Sends viral patterns to Gemini │
          │  Returns: 7 scripts (JSON)      │
          │  Each script contains:          │
          │  • Hook line                    │
          │  • Why it will go viral         │
          │  • Scene-by-scene shooting guide│
          │  • Shooting tips                │
          └────────────────┬────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │  STEP 5 — WRITE REPORT          │
          │  report_generator.py            │
          │  Renders clean Markdown doc     │
          │  Timestamped filename           │
          │  Returns: .md file path         │
          └────────────────┬────────────────┘
                           │
          ┌────────────────▼────────────────┐
          │  STEP 6 — CLEANUP               │
          │  scraper.cleanup_downloads()    │
          │  Deletes MP4s from /downloads   │
          │  Cache persists for next run    │
          └─────────────────────────────────┘
```

---

## File Architecture

```
instagram-agent/
│
├── main.py                  ← Agent orchestrator (6-step loop)
├── config.py                ← All settings (cost / quality knobs)
│
├── scraper.py               ← Apify scraping + MP4 download + cleanup
├── analyzer.py              ← Gemini video analysis + ffmpeg compression
├── suggestion_engine.py     ← 7 viral script generator (Gemini)
├── report_generator.py      ← Client-ready Markdown writer
│
├── gemini_client.py         ← Singleton Gemini client + retry/backoff
├── cache.py                 ← SHA-256 file-based analysis cache
│
├── cache/
│   └── analysis_cache.json  ← Persisted video analysis results
├── downloads/               ← Temp MP4 storage (auto-deleted after run)
│
├── .env                     ← API keys (never commit)
├── requirements.txt         ← Pinned dependencies
└── README.md                ← Setup + usage guide
```

---

## Data Flow

```
Apify API
    │
    │  JSON (posts metadata)
    ▼
scraper.py ──────────────────────────────────────────────────┐
    │                                                         │
    │  MP4 download                                           │
    ▼                                                         │
analyzer.py                                                   │
    │                                                         │
    ├── cache.py (SHA-256 lookup)                             │
    │       └── HIT: return cached JSON instantly ($0.00)    │
    │                                                         │
    ├── ffmpeg (compress: 5MB → 700KB, -86% tokens)          │
    │                                                         │
    └── gemini_client.py                                      │
            │                                                 │
            │  Upload + generate_content                      │
            ▼                                                 │
        Gemini 2.5 Flash API                                  │
            │                                                 │
            │  Structured JSON (12 fields)                    │
            ▼                                                 │
        cache.py (save result)                                │
            │                                                 │
            ▼                                                 │
      analysis dict ◄────────────────────────────────────────┘
            │
            ▼
suggestion_engine.py
            │
            │  Viral pattern prompt + 7-script schema
            ▼
        Gemini 2.5 Flash API
            │
            │  7 structured scripts (JSON)
            ▼
report_generator.py
            │
            │  Renders Markdown
            ▼
   @username_YYYY-MM-DD_HHMMSS_scripts.md
```

---

## Component Responsibilities

| File | Responsibility | API Used |
|------|---------------|----------|
| `main.py` | Orchestration, step sequencing, error recovery | — |
| `config.py` | Centralised settings — one place to tune cost vs quality | — |
| `scraper.py` | Fetch post metadata, download MP4s, cleanup | Apify |
| `analyzer.py` | Compress video, check cache, run multimodal analysis | Gemini Files + Models |
| `suggestion_engine.py` | Generate 7 viral scripts from pattern signals | Gemini Models |
| `report_generator.py` | Render the final client document | — |
| `gemini_client.py` | Singleton client, retry with exponential backoff | Gemini |
| `cache.py` | SHA-256 keyed JSON cache, persisted to disk | — |

---

## Cost Optimisation Built In

| Mechanism | How it works | Saving |
|-----------|-------------|--------|
| **SHA-256 cache** | Skips Gemini upload if video was analysed before | 100% on repeat runs |
| **ffmpeg compression** | Compresses 5MB → 700KB before upload | ~86% token reduction |
| **Structured output schema** | Forces valid JSON — no hallucination retries | Eliminates wasted calls |
| **Singleton Gemini client** | One auth round-trip for entire run | Minor overhead saving |
| **Exponential backoff retry** | Recovers from 429/503 without aborting the run | Prevents wasted full runs |

**Typical costs:**

| Scenario | Gemini Cost | Apify Cost |
|----------|------------|------------|
| First run — 2 reels (with ffmpeg) | ~$0.001–0.002 | ~$0.01–0.05 |
| First run — 2 reels (no ffmpeg) | ~$0.003–0.006 | ~$0.01–0.05 |
| Repeat run — same profile | **$0.00** (cache) | ~$0.01–0.05 |

---

## Output Format

```
@username_2026-05-23_151627_scripts.md
│
├── PART 1 — Viral Content Analysis
│   ├── Reel 1: [shortcode] — XXX,XXX views
│   │   ├── Summary
│   │   ├── What worked table (hook, pacing, audio, text)
│   │   └── Why it went viral (bullet points)
│   ├── Reel 2: ...
│   └── Key Viral Patterns Summary
│
└── PART 2 — Content Scripts
    ├── Script 1: [Title]
    │   ├── Why this will go viral
    │   ├── Quick-ref (length, hook, setting, outfit, props, audio)
    │   ├── Scene 1: action / say / expression / text on screen
    │   ├── Scene 2: ...
    │   └── Shooting Tips (3 practical tips)
    ├── Script 2 ...
    ├── Script 3 ...
    ├── Script 4 ...
    ├── Script 5 ...
    ├── Script 6 ...
    └── Script 7 ...
```

---

## Error Handling

| Failure point | Behaviour |
|--------------|-----------|
| Apify API down | Retry 3x with 5s → 10s → 20s backoff |
| One video download fails | Skip that reel, continue with remaining |
| Gemini upload fails | Retry 3x with 2s → 4s → 8s backoff |
| ffmpeg not installed | Log warning, upload original file — run continues |
| All videos fail to analyse | Exit with clear error message |
| Unicode in Gemini output | Handled by UTF-8 stdout reconfiguration |

---

## How to Run

```bash
# 1. Activate virtual environment
venv\Scripts\activate          # Windows
source venv/bin/activate       # Mac/Linux

# 2. Set UTF-8 output (Windows)
$env:PYTHONIOENCODING='utf-8'

# 3. Run
python main.py <username>
python main.py <username> --max-posts 20 --top-n 3

# Output
# --> @username_YYYY-MM-DD_HHMMSS_scripts.md
```

---

## Configuration Knobs (`config.py`)

| Setting | Default | Effect |
|---------|---------|--------|
| `MAX_POSTS` | 15 | Posts fetched from Apify |
| `TOP_N_REELS` | 2 | Reels downloaded and analysed |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Model used for all Gemini calls |
| `COMPRESS_VIDEO` | `True` | Enable/disable ffmpeg compression |
| `TARGET_HEIGHT` | `720` | Compression target resolution |
| `VIDEO_CRF` | `28` | Compression quality (lower = bigger file) |
| `MAX_VIDEO_MB` | `1.5` | Skip compression if already under this |
| `DELETE_DOWNLOADS_AFTER_RUN` | `True` | Auto-delete MP4s after analysis |

---

*Instagram Agent — Built for digital marketing agencies*
