"""
suggestion_engine.py -- Client-ready viral script generator.

Output: 7 scripts, each with:
  - Why it will go viral (grounded in what worked for this profile)
  - Hook line (exact first words/frame)
  - Scene-by-scene shooting guide for the creator
  - Simple, practical shooting tips
  - No editor content
"""

import json
import os

from google.genai import types

from . import config
from . import gemini_client as gc


# â”€â”€ Scene schema â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

SCENE_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "scene_number":       types.Schema(type=types.Type.INTEGER),
        "duration_seconds":   types.Schema(type=types.Type.INTEGER),
        "what_to_do":         types.Schema(
            type=types.Type.STRING,
            description="Exact physical action the creator does. Be specific.",
        ),
        "what_to_say":        types.Schema(
            type=types.Type.STRING,
            description="Word-for-word dialogue. Empty string if scene is silent.",
        ),
        "facial_expression":  types.Schema(
            type=types.Type.STRING,
            description="Specific expression/body language (e.g. 'eyebrows raised, shocked look').",
        ),
        "text_on_screen":     types.Schema(
            type=types.Type.STRING,
            description="Short text that should appear on screen in this scene (max 6 words). Empty if none.",
        ),
    },
    required=["scene_number", "duration_seconds", "what_to_do",
              "what_to_say", "facial_expression", "text_on_screen"],
)


# â”€â”€ Script schema â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

SCRIPT_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "idea_number":       types.Schema(type=types.Type.INTEGER),
        "title":             types.Schema(type=types.Type.STRING),
        "why_viral":         types.Schema(
            type=types.Type.STRING,
            description="2-3 sentences explaining exactly why this will go viral, referencing the patterns from the top reels.",
        ),
        "hook_line":         types.Schema(
            type=types.Type.STRING,
            description="The exact first words shown or spoken. Must stop the scroll instantly.",
        ),
        "video_length_seconds": types.Schema(type=types.Type.INTEGER),
        "setting":           types.Schema(
            type=types.Type.STRING,
            description="Where to film (e.g. 'clinic desk, white wall background').",
        ),
        "outfit":            types.Schema(
            type=types.Type.STRING,
            description="What to wear for the whole video.",
        ),
        "props":             types.Schema(
            type=types.Type.ARRAY,
            items=types.Schema(type=types.Type.STRING),
            description="Physical items needed on camera. Keep it minimal.",
        ),
        "audio_vibe":        types.Schema(
            type=types.Type.STRING,
            description="Simple description of background audio style (e.g. 'upbeat trending Bollywood beat').",
        ),
        "scenes":            types.Schema(
            type=types.Type.ARRAY,
            items=SCENE_SCHEMA,
        ),
        "shooting_tips":     types.Schema(
            type=types.Type.ARRAY,
            items=types.Schema(type=types.Type.STRING),
            description="2-3 practical tips for the creator to nail the shoot.",
        ),
    },
    required=["idea_number", "title", "why_viral", "hook_line",
              "video_length_seconds", "setting", "outfit", "props",
              "audio_vibe", "scenes", "shooting_tips"],
)


# â”€â”€ Top-level schema â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

OUTPUT_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "niche":           types.Schema(type=types.Type.STRING),
        "target_audience": types.Schema(type=types.Type.STRING),
        "viral_patterns_summary": types.Schema(
            type=types.Type.STRING,
            description="2-3 sentences summarising the shared patterns across the top viral reels.",
        ),
        "scripts": types.Schema(
            type=types.Type.ARRAY,
            items=SCRIPT_SCHEMA,
            minItems=7,
            maxItems=7,
        ),
    },
    required=["niche", "target_audience", "viral_patterns_summary", "scripts"],
)


class SuggestionEngine:
    def __init__(self, api_key: str = None):
        api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required.")
        self.client = gc.get_client(api_key)
        self.model = config.GEMINI_MODEL

    def generate_suggestions(self, analyses: list[dict]) -> dict:
        """
        Generate 7 production-ready viral Reel scripts for the creator.
        Each script is grounded in the patterns that made this profile's
        top content go viral.
        """
        # Summarise what actually worked
        signals = []
        for i, a in enumerate(analyses, 1):
            signals.append(
                f"Viral Reel {i} ({a.get('views', '?')} views if available):\n"
                f"  Hook type: {a.get('hook_type', '?')}\n"
                f"  Pacing: {a.get('pacing', '?')}\n"
                f"  Audio mood: {a.get('audio_mood', '?')}\n"
                f"  Visual style: {a.get('visual_style', '?')}\n"
                f"  Text shown on screen: {a.get('text_content', 'none')}\n"
                f"  Viral factors: {', '.join(a.get('viral_factors', []))}\n"
                f"  Summary: {a.get('summary', '')}"
            )
        signals_text = "\n\n".join(signals)

        niche    = analyses[0].get("niche", "general") if analyses else "general"
        audience = analyses[0].get("target_audience", "general") if analyses else "general"

        prompt = f"""
You are a viral content strategist writing scripts for a digital marketing agency.

CLIENT PROFILE:
- Niche: {niche}
- Audience: {audience}

WHAT ALREADY WENT VIRAL FOR THIS CREATOR (learn every pattern):
{signals_text}

YOUR JOB:
Write exactly 7 Instagram Reel scripts the creator can film TODAY.
Every script MUST:
1. Be grounded in the viral patterns above â€” explain why SPECIFICALLY it will work
2. Have an explosive hook that stops the scroll in 0-2 seconds
3. Be 10-25 seconds long (shorter = more viral)
4. Include a word-for-word script for every scene
5. Be easy to film alone â€” no team, no complex setup, one camera angle
6. Be relevant to the niche ({niche}) and resonate with: {audience}
7. Have genuine explosive viral potential â€” no filler ideas

SCRIPT QUALITY RULES:
- Dialogue must sound natural, not scripted or robotic
- Every scene must earn its place â€” cut anything that slows it down
- The hook is everything â€” the first 2 seconds must be irresistible
- Mix formats: some humor, some education, some emotion, some transformation
- Do NOT repeat the same format twice across the 7 scripts
- Text on screen should be max 6 words, punchy, and add to what is being said
"""

        response = gc.generate_with_retry(
            client=self.client,
            model=self.model,
            contents=prompt,
            generation_config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=OUTPUT_SCHEMA,
            ),
        )
        return json.loads(response.text)
