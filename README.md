# 📸 Instagram Viral Reel Analyser

> **Powered by Gemini 2.5 Flash + Apify**
> Scrapes a profile's top Reels, analyses them with multimodal AI, and generates niche-specific content ideas — all in one command.

---

## ✨ What it does

1. **Scrapes** recent posts from any public Instagram profile via Apify
2. **Ranks** Reels by view count
3. **Compresses** videos with ffmpeg (−70–86% size → lower API cost)
4. **Analyses** each Reel with Gemini 2.5 Flash — structured JSON output (hook type, pacing, viral factors, etc.)
5. **Caches** results by video hash — repeat runs cost **$0.00**
6. **Generates** 3 tailored content ideas matching the viral patterns
7. **Reports** a rich Markdown file with engagement table, per-reel breakdown, and run-cost stats
8. **Cleans up** downloaded videos automatically

---

## ⚙️ Prerequisites

| Requirement | Notes |
|---|---|
| Python 3.11+ | `python --version` |
| ffmpeg | [Install guide](https://ffmpeg.org/download.html) — needed for compression |
| Gemini API key | [Get one free](https://aistudio.google.com/app/apikey) |
| Apify API token | [Get one free](https://apify.com/) — ~5 credits per run |

---

## 🚀 Setup

```bash
# 1. Clone / navigate to project
cd instagram-agent

# 2. Create and activate virtualenv
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create .env file
copy .env.example .env       # then fill in your keys
```

**.env file:**
```
GEMINI_API_KEY=your_gemini_key_here
APIFY_API_TOKEN=your_apify_token_here
```

---

## 💻 Usage

```bash
# Basic — analyse top 2 Reels from last 15 posts
python main.py <username>

# Custom — fetch 30 posts, analyse top 5 Reels
python main.py <username> --max-posts 30 --top-n 5

# Example
python main.py fashionwith_ko.emily --max-posts 20 --top-n 3
```

### Output

```
instagram-agent/
├── <username>_2026-05-23_143022_analysis.md   ← Timestamped report
└── cache/
    └── analysis_cache.json                    ← Persists across runs
```

---

## 💰 Cost Guide

| Scenario | Gemini Cost | Apify Cost |
|---|---|---|
| First run — 2 Reels (5 MB each, compressed) | ~$0.001–0.003 | ~5 credits |
| Second run — same profile | **$0.00** (cache hit) | ~5 credits |
| First run — no ffmpeg (raw video) | ~$0.005–0.015 | ~5 credits |

> **Tip:** Apify's free tier gives 5 USD credits/month. The `instagram-scraper` actor uses ~$0.01–0.05 per run depending on post count.

---

## 🏗️ Architecture

```
main.py               ← Agent orchestrator (6-step tool-dispatch loop)
├── config.py         ← All tuneable settings (cost vs quality knobs)
├── scraper.py        ← Apify client + retry + cleanup
├── analyzer.py       ← Gemini multimodal analysis + compression + cache
├── suggestion_engine.py  ← Niche-aware content ideas
├── report_generator.py   ← Rich Markdown report writer
├── gemini_client.py  ← Singleton client + exponential backoff retry
└── cache.py          ← SHA-256 file-based analysis cache
```

---

## 🔧 Configuration

Edit `config.py` to tune cost vs quality:

```python
COMPRESS_VIDEO = True      # Set False to skip compression
TARGET_HEIGHT = 720        # Lower = smaller file = cheaper
VIDEO_CRF = 28             # Higher = more compression (28 is visually fine)
MAX_VIDEO_MB = 1.5         # Skip compression if file already under this
DELETE_DOWNLOADS_AFTER_RUN = True  # Keep videos for manual review if False
```
