"""
report_generator.py -- Client-ready content script document.

Format:
  Header  â€” profile, niche, brand voice
  Section 1 â€” Viral Content Analysis (what went viral + why)
  Section 2 â€” 7 Content Scripts (client shooting guide only)
  Footer  â€” run stats
"""

import os
from datetime import datetime

from . import config


class ReportGenerator:
    def generate(
        self,
        username: str,
        all_posts_df,
        reels_analysed: list[dict],
        suggestions: dict,
        run_stats: dict,
    ) -> str:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        filename  = f"{username}_{timestamp}_scripts.md"
        filepath  = os.path.join(config.REPORTS_DIR, filename)

        L = []
        w = L.append

        niche    = suggestions.get("niche", "N/A")
        audience = suggestions.get("target_audience", "N/A")

        # â”€â”€ HEADER â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        w(f"# Content Script Package")
        w(f"### Client: @{username}")
        w(f"**Niche:** {niche}  |  **Target Audience:** {audience}  |  "
          f"**Generated:** {datetime.now().strftime('%B %d, %Y')}")
        w("")
        w("> This document contains a viral content analysis and 7 ready-to-film scripts.")
        w("> Each script is designed for maximum engagement based on what has already worked for this profile.")
        w("")

        # â”€â”€ SECTION 1: VIRAL CONTENT ANALYSIS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        w("---")
        w("# PART 1 â€” Viral Content Analysis")
        w("")
        w("*These are the top-performing Reels from this profile. "
          "Every script in Part 2 is built on the patterns that made these go viral.*")
        w("")

        for item in reels_analysed:
            sc    = item["shortcode"]
            views = item["views"]
            url   = item.get("url", "#")
            an    = item["analysis"]

            w(f"---")
            w(f"## [{sc}]({url}) â€” {views:,} views")
            w("")
            w(f"**Summary:** {an.get('summary', '')}")
            w("")
            w(f"| What worked | Detail |")
            w(f"|-------------|--------|")
            w(f"| Hook | {an.get('hook_type', 'N/A').replace('_', ' ').title()} (first {an.get('hook_duration_seconds', '?')}s) |")
            w(f"| Visual style | {an.get('visual_style', 'N/A').replace('_', ' ').title()} |")
            w(f"| Pacing | {an.get('pacing', 'N/A').replace('_', ' ').title()} |")
            w(f"| Audio | {an.get('audio_mood', 'N/A').replace('_', ' ').title()} |")
            tov = an.get("text_content", "")
            if tov:
                w(f"| Text on screen | \"{tov}\" |")
            w("")
            viral = an.get("viral_factors", [])
            if viral:
                w("**Why it went viral:**")
                for v in viral:
                    w(f"- {v}")
            w("")

        # Viral patterns summary
        vps = suggestions.get("viral_patterns_summary", "")
        if vps:
            w("---")
            w("## Key Viral Patterns (Applied to All 7 Scripts Below)")
            w("")
            w(f"> {vps}")
            w("")

        # â”€â”€ SECTION 2: 7 SCRIPTS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        w("---")
        w("# PART 2 â€” Content Scripts")
        w("")
        w("*7 ready-to-film scripts. Each one is grounded in the viral patterns above "
          "and has been designed for explosive reach.*")
        w("")

        for script in suggestions.get("scripts", []):
            num    = script.get("idea_number", "?")
            title  = script.get("title", "Untitled")
            why    = script.get("why_viral", "")
            hook   = script.get("hook_line", "")
            secs   = script.get("video_length_seconds", "?")
            setting = script.get("setting", "")
            outfit  = script.get("outfit", "")
            props   = script.get("props", [])
            audio   = script.get("audio_vibe", "")
            scenes  = script.get("scenes", [])
            tips    = script.get("shooting_tips", [])

            w("---")
            w(f"## Script {num}: {title}")
            w("")
            w(f"**Why this will go viral:**")
            w(f"> {why}")
            w("")

            # Quick-reference info box
            w(f"| | |")
            w(f"|---|---|")
            w(f"| **Video length** | {secs} seconds |")
            w(f"| **Hook** | *\"{hook}\"* |")
            w(f"| **Setting** | {setting} |")
            w(f"| **Outfit** | {outfit} |")
            if props:
                w(f"| **Props needed** | {', '.join(props)} |")
            w(f"| **Background audio** | {audio} |")
            w("")

            # Scene-by-scene script
            w("### Shooting Script")
            w("")
            for sc in scenes:
                sn  = sc.get("scene_number", "?")
                dur = sc.get("duration_seconds", "?")
                do  = sc.get("what_to_do", "")
                say = sc.get("what_to_say", "")
                exp = sc.get("facial_expression", "")
                txt = sc.get("text_on_screen", "")

                # Clean up 'Empty string' literals Gemini occasionally returns
                def clean(v): return "" if (not v or v.strip().lower() in
                    ("empty string", "none", "n/a", "-")) else v.strip()
                say = clean(say); exp = clean(exp); txt = clean(txt)

                w(f"**Scene {sn}** ({dur}s)")
                w(f"- **Action:** {do}")
                if say:
                    w(f"- **Say:** *\"{say}\"*")
                else:
                    w(f"- **Say:** *(Silent â€” expression tells the story)*")
                if exp:
                    w(f"- **Expression:** {exp}")
                if txt:
                    w(f"- **Text on screen:** \"{txt}\"")
                w("")

            # Shooting tips
            if tips:
                w("### Shooting Tips")
                for tip in tips:
                    w(f"- {tip}")
            w("")

        # â”€â”€ FOOTER: Run Stats â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
        w("---")
        w("*Report generated by Instagram Agent*  ")
        elapsed  = run_stats.get("elapsed_seconds", 0)
        c_hits   = run_stats.get("cache_hits", 0)
        w(f"*Run time: {elapsed:.0f}s | Cache hits: {c_hits} | "
          f"Cost: {'~$0.00 (cached)' if c_hits == len(reels_analysed) else '~$0.002-$0.006'}*")
        w("")

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(L))

        return filepath
