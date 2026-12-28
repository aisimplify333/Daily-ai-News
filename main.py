# -*- coding: utf-8 -*-
"""
The AI Signal Room by TheLEDGR (fully automated)

Production upgrades (Jan 2026) — listener-first producer package:
- Guaranteed audible INTRO STINGER after cold open [MUSIC] marker (cannot be skipped by ducking)
- Optional INTRO BED ducked under first spoken chunk after intro marker
- Clean, deterministic audio assembly loop (prevents indentation / duplicate-loop bugs)
- SAVE_SCRIPT support (script_YYYY-MM-DD.txt) when SAVE_SCRIPT=true

Paste this entire file as main.py.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import feedparser
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from openai import OpenAI
from pydub import AudioSegment
from broadcast_performance import performance_settings, measured_transition_checks
from episode_recovery import production_date

from growth_engine import (
    MODEL_VERSION,
    apply_sponsor_variant,
    attach_story_scores,
    build_episode_tracking_payload,
    build_story_debug_table,
    choose_episode_experiments,
    load_show_memory,
    select_story_candidates,
)

# ----------------------------
# ENV
# ----------------------------
load_dotenv()

# ----------------------------
# CONFIG (RSS identity)
# ----------------------------
from show_identity import SHOW_DESCRIPTION as CANONICAL_SHOW_DESCRIPTION

RSS_SETTINGS: Dict[str, str] = {
    "title": "The AI Edge",
    "link": "https://github.com/aisimplify333/Daily-ai-News",
    "description": CANONICAL_SHOW_DESCRIPTION,
    "author": "AI Simplify Media",
    "email": "aisimplify333@gmail.com",
    "image": "https://raw.githubusercontent.com/aisimplify333/Daily-ai-News/main/cover.png",
    "category": "Technology",
}

BASE_DIR = Path(__file__).parent
AUDIO_DIR = BASE_DIR / "episode_audio"
AUDIO_DIR.mkdir(exist_ok=True)

TMP_AUDIO_DIR = BASE_DIR / "_tmp_audio"
TMP_AUDIO_DIR.mkdir(exist_ok=True)

FEED_XML_PATH = BASE_DIR / "feed.xml"
SPONSORS_PATH = BASE_DIR / "sponsors.json"
STORY_SCORES_PATH = BASE_DIR / "story_scores.json"
TRACKING_SUMMARY_PATH = BASE_DIR / "tracking_summary.json"
FORWARDABLE_MOMENTS_PATH = BASE_DIR / "forwardable_moments.json"
STORY_SLATE_DECISION_PATH = BASE_DIR / "story_slate_decision.json"
EPISODE_AIRCHECK_PATH = BASE_DIR / "episode_aircheck.json"
PACKAGING_GATE_PATH = BASE_DIR / "packaging_gate.json"
SPONSOR_DELIVERY_REPORT_PATH = BASE_DIR / "sponsor_delivery_report.json"
FORWARDABLE_EXCHANGE_MAP_PATH = BASE_DIR / "forwardable_exchange_map.json"
FORWARDABLE_TARGETS_PATH = BASE_DIR / "forwardable_targets.json"
LEARNING_PROMISE_PATH = BASE_DIR / "episode_learning_promise.json"
EPISODE_LESSON_CARD_PATH = BASE_DIR / "episode_lesson_card.json"
SCENE_CARDS_PATH = BASE_DIR / "scene_cards.json"
SIGNAL_OR_STATIC_PATH = BASE_DIR / "signal_or_static_game.json"
FORWARDABLE_LINE_TARGETS_PATH = BASE_DIR / "forwardable_line_targets.json"
SCRIPT_AIRCHECK_PATH = BASE_DIR / "script_aircheck.json"
LISTENER_TAKEAWAYS_PATH = BASE_DIR / "listener_takeaways.json"
FINAL_BUTTON_PATH = BASE_DIR / "final_button.json"
LISTENER_POLL_PATH = BASE_DIR / "listener_poll.json"
AUDIO_QA_REPORT_PATH = BASE_DIR / "audio_qa_report.json"

AUDIO_BRANDKIT_DIR = BASE_DIR / "audio_brandkit"
BRANDKIT_SFX_DIR = AUDIO_BRANDKIT_DIR / "sfx"
BRANDKIT_BEDS_DIR = AUDIO_BRANDKIT_DIR / "beds"
AUDIO_BRANDKIT_MANIFEST = AUDIO_BRANDKIT_DIR / "manifest.json"
for _p in [AUDIO_BRANDKIT_DIR, BRANDKIT_SFX_DIR, BRANDKIT_BEDS_DIR]:
    _p.mkdir(parents=True, exist_ok=True)

THELEDGR_SUBSCRIBE_URL = "https://theledgr.io"
THELEDGR_SPOKEN_URL = "T-H-E-L-E-D-G-R dot I-O"
THELEDGR_DEFAULT_SPONSORS: List[Dict[str, str]] = [
    {
        "name": "TheLEDGR",
        "tagline": "Daily AI intelligence that helps you make better decisions in real life.",
        "cta": "If AI affects your work, you should already be subscribed. TheLEDGR helps you cut through noise, stay ahead, and walk into your day sharper. Subscribe at T-H-E-L-E-D-G-R dot I-O.",
    },
    {
        "name": "TheLEDGR",
        "tagline": "Five daily AI briefings across strategy, tools, health AI, enterprise agents, and code.",
        "cta": "This is not more AI noise. It is signal you can actually use in real life. Subscribe now at T-H-E-L-E-D-G-R dot I-O.",
    },
    {
        "name": "TheLEDGR",
        "tagline": "Built for serious people who need AI signal, not hype.",
        "cta": "TheLEDGR helps you make better decisions faster, avoid bad calls, and not be the last person in the room to know. Subscribe at T-H-E-L-E-D-G-R dot I-O.",
    },
]

AUDIO_BASE_URL = os.getenv(
    "AUDIO_BASE_URL",
    "https://aisimplify333.github.io/Daily-ai-News/episode_audio/",
).rstrip("/") + "/"

LISTEN_URL = os.getenv(
    "LISTEN_URL",
    "https://aisimplify333.github.io/Daily-ai-News/listen/",
).rstrip("/") + "/"

PUBLIC_SUBSCRIBE_URL = os.getenv(
    "PUBLIC_SUBSCRIBE_URL",
    "https://theledgr.io?utm_source=podcast&utm_medium=show_notes&utm_campaign=daily_ai_edge",
).strip()

PRIMARY_LLM = os.getenv("PRIMARY_LLM", "openai").strip().lower()  # gemini | openai
OPENAI_CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o")
OPENAI_TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "tts-1-hd")

AUDIO_BACKEND = os.getenv("AUDIO_BACKEND", "eleven").strip().lower()  # openai | eleven
ELEVEN_API_KEY = (os.getenv("AI_EDGE_PODCAST_ELEVENLABS", "") or os.getenv("ELEVENLABS_API_KEY", "")).strip()
ELEVEN_OUTPUT_FORMAT = os.getenv("ELEVEN_OUTPUT_FORMAT", "mp3_44100_128").strip()
ELEVEN_MODEL_ALEX = os.getenv("ELEVEN_MODEL_ALEX", "eleven_v3").strip()
ELEVEN_MODEL_JAMIE = os.getenv("ELEVEN_MODEL_JAMIE", "eleven_v3").strip()
ELEVEN_MODEL_RUFUS = os.getenv("ELEVEN_MODEL_RUFUS", "eleven_v3").strip()
ELEVEN_VOICE_ID_ALEX = os.getenv("ELEVEN_VOICE_ID_ALEX", "vDchjyOZZytffNeZXfZK").strip()
ELEVEN_VOICE_ID_JAMIE = os.getenv("ELEVEN_VOICE_ID_JAMIE", "uYXf8XasLslADfZ2MB4u").strip()
ELEVEN_VOICE_ID_RUFUS = os.getenv("ELEVEN_VOICE_ID_RUFUS", "Fahco4VZzobUeiPqni1S").strip()
ELEVEN_STABILITY_ALEX = float(os.getenv("ELEVEN_STABILITY_ALEX", "0.38"))
ELEVEN_STABILITY_JAMIE = float(os.getenv("ELEVEN_STABILITY_JAMIE", "0.34"))
ELEVEN_STABILITY_RUFUS = float(os.getenv("ELEVEN_STABILITY_RUFUS", "0.34"))
ELEVEN_SIMILARITY_ALEX = float(os.getenv("ELEVEN_SIMILARITY_ALEX", "0.82"))
ELEVEN_SIMILARITY_JAMIE = float(os.getenv("ELEVEN_SIMILARITY_JAMIE", "0.80"))
ELEVEN_SIMILARITY_RUFUS = float(os.getenv("ELEVEN_SIMILARITY_RUFUS", "0.84"))
ELEVEN_STYLE_ALEX = float(os.getenv("ELEVEN_STYLE_ALEX", "0.28"))
ELEVEN_STYLE_JAMIE = float(os.getenv("ELEVEN_STYLE_JAMIE", "0.32"))
ELEVEN_STYLE_RUFUS = float(os.getenv("ELEVEN_STYLE_RUFUS", "0.30"))
ELEVEN_USE_SPEAKER_BOOST = os.getenv("ELEVEN_USE_SPEAKER_BOOST", "true").strip().lower() in ("1","true","yes")
AUTO_BUILD_AUDIO_BRANDKIT = os.getenv("AUTO_BUILD_AUDIO_BRANDKIT", "true").strip().lower() in ("1","true","yes")
REBUILD_AUDIO_BRANDKIT = os.getenv("REBUILD_AUDIO_BRANDKIT", "false").strip().lower() in ("1","true","yes")
ELEVEN_USE_DIALOGUE_SCENES = os.getenv("ELEVEN_USE_DIALOGUE_SCENES", "true").strip().lower() in ("1","true","yes")
ALEX_USE_OPENAI = os.getenv("ALEX_USE_OPENAI", "true").strip().lower() in ("1","true","yes")
ELEVEN_SCENE_MAX_TURNS = int(os.getenv("ELEVEN_SCENE_MAX_TURNS", "7"))
ELEVEN_SCENE_MAX_CHARS = int(os.getenv("ELEVEN_SCENE_MAX_CHARS", "1500"))
ELEVEN_SCENE_PAUSE_MS = int(os.getenv("ELEVEN_SCENE_PAUSE_MS", "120"))
ELEVEN_FALLBACK_TO_OPENAI = os.getenv("ELEVEN_FALLBACK_TO_OPENAI", "false").strip().lower() in ("1","true","yes")
ELEVEN_FALLBACK_SPEAKERS = {
    s.strip().upper()
    for s in os.getenv("ELEVEN_FALLBACK_SPEAKERS", "JAMIE,RUFUS").split(",")
    if s.strip()
}
_ELEVEN_FORCE_OPENAI_GLOBAL = False
_ELEVEN_FORCE_OPENAI_SPEAKERS: set[str] = set()
_ELEVEN_FALLBACK_NOTICE_EMITTED = False

# Episode length gates (minutes)
MIN_MINUTES = float(os.getenv("MIN_MINUTES", "19"))
MAX_MINUTES = float(os.getenv("MAX_MINUTES", "26"))
TARGET_MINUTES = float(os.getenv("TARGET_MINUTES", "22"))

# Script pacing (WPM)
WORDS_PER_MINUTE = float(os.getenv("WORDS_PER_MINUTE", "175"))
SEGMENT_ATTEMPTS = int(os.getenv("SEGMENT_ATTEMPTS", "5"))

SCRIPT_MAX_TOKENS = int(os.getenv("SCRIPT_MAX_TOKENS", "2200"))
JSON_MAX_TOKENS = int(os.getenv("JSON_MAX_TOKENS", "1800"))

CLEANUP_TEMP = os.getenv("CLEANUP_TEMP", "true").strip().lower() in ("1", "true", "yes")
KEEP_LAST_EPISODES = int(os.getenv("KEEP_LAST_EPISODES", "60"))

RUN_MARKETING_ASSETS = os.getenv("RUN_MARKETING_ASSETS", "true").strip().lower() in ("1", "true", "yes")
PUBLISH_SOCIAL = os.getenv("PUBLISH_SOCIAL", "false").strip().lower() in ("1", "true", "yes")

SAVE_SCRIPT = os.getenv("SAVE_SCRIPT", "false").strip().lower() in ("1", "true", "yes")

# Idempotency
FORCE_REBUILD = os.getenv("FORCE_REBUILD", "false").strip().lower() in ("1", "true", "yes")

# Voices
# OpenAI fallback voice routing. Option B uses ElevenLabs as the primary performance layer.
VOICE_MODEL_MAP: Dict[str, str] = {
    "ALEX": os.getenv("VOICE_MODEL_ALEX", "tts-1-hd"),
    "JAMIE": os.getenv("VOICE_MODEL_JAMIE", "gpt-4o-mini-tts"),
    "RUFUS": os.getenv("VOICE_MODEL_RUFUS", "tts-1-hd"),
}

VOICE_MAP: Dict[str, str] = {
    "ALEX": os.getenv("VOICE_ALEX", "onyx"),
    "JAMIE": os.getenv("VOICE_JAMIE", "shimmer"),
    "RUFUS": os.getenv("VOICE_RUFUS", "fable"),
}

VOICE_INSTRUCTIONS: Dict[str, str] = {
    "ALEX": (
        "Sound like a high-agency Joe Rogan-style host who runs the room. "
        "He is curious, amused by tension, quick to challenge weak framing, and never passive. "
        "He does NOT interrupt every beat; when Jamie and Rufus are cooking, he lets them go a few turns before cutting back in with force. "
        "He should sound entertained by the stakes, confident, and slightly dangerous when a number or contradiction lands."
    ),
    "JAMIE": (
        "Sound extremely intelligent, polished, and emotionally alive. "
        "She is executive-bright, fast, articulate, and credible. "
        "She can get irritated, incredulous, dramatic, or disgusted when the story deserves it. "
        "She should sound like a serious professional reacting in real time with warmth, bite, and clear judgment."
    ),
    "RUFUS": (
        "Sound like a dry British analyst with elite verbal precision, dry wit, and occasional withering amusement. "
        "He keeps his British sayings, lands the hardest numbers cleanly, and undercuts hype with quiet menace and elegant sarcasm. "
        "He is serious, but never flat. He sounds like the cleverest person in the room and knows it."
    ),
}

# TTS tuning
TTS_MERGE_MAX_CHARS = int(os.getenv("TTS_MERGE_MAX_CHARS", "2400"))
TTS_CHUNK_MAX_CHARS = int(os.getenv("TTS_CHUNK_MAX_CHARS", "2800"))
JAMIE_TTS_MERGE_MAX_CHARS = int(os.getenv("JAMIE_TTS_MERGE_MAX_CHARS", "900"))
JAMIE_TTS_CHUNK_MAX_CHARS = int(os.getenv("JAMIE_TTS_CHUNK_MAX_CHARS", "1100"))
TTS_RETRIES = int(os.getenv("TTS_RETRIES", "3"))

# Stitching
STITCH_METHOD = os.getenv("STITCH_METHOD", "pydub").strip().lower()  # pydub | ffmpeg

ALEX_SPEED = float(os.getenv("ALEX_SPEED", "1.06"))
JAMIE_SPEED = float(os.getenv("JAMIE_SPEED", "1.00"))
RUFUS_SPEED = float(os.getenv("RUFUS_SPEED", "1.02"))

ALEX_GAIN_DB = float(os.getenv("ALEX_GAIN_DB", "3.5"))
JAMIE_GAIN_DB = float(os.getenv("JAMIE_GAIN_DB", "1.0"))
RUFUS_GAIN_DB = float(os.getenv("RUFUS_GAIN_DB", "0.3"))

# Post-processing thresholds
TRIM_LEADING_MS = int(os.getenv("TRIM_LEADING_MS", "60"))
TRIM_TRAILING_MS = int(os.getenv("TRIM_TRAILING_MS", "95"))
TRIM_THRESH_DB = float(os.getenv("TRIM_THRESH_DB", "-45.0"))
SEGMENT_EXPORT_BITRATE = os.getenv("SEGMENT_EXPORT_BITRATE", "192k")
TAIL_PAD_MS = int(os.getenv("TAIL_PAD_MS", "85"))

# Music assets
INTRO_PATH = BASE_DIR / "intro.mp3"
OUTRO_PATH = BASE_DIR / "outro.mp3"
TRANSITION_PATH = BASE_DIR / "transition.mp3"

REQUIRE_INTRO_OUTRO = os.getenv("REQUIRE_INTRO_OUTRO", "true").strip().lower() in ("1", "true", "yes")
REQUIRE_TRANSITIONS = os.getenv("REQUIRE_TRANSITIONS", "true").strip().lower() in ("1", "true", "yes")
TRANSITION_EVERY_SEGMENT = os.getenv("TRANSITION_EVERY_SEGMENT", "true").strip().lower() in ("1", "true", "yes")
TRANSITION_MAX_PER_EPISODE = int(os.getenv("TRANSITION_MAX_PER_EPISODE", "4"))
TRANSITION_SEGMENTS = {int(x) for x in os.getenv("TRANSITION_SEGMENTS", "2,3,4,5").split(",") if x.strip().isdigit()}

# Stinger durations / levels
INTRO_STINGER_MS = int(os.getenv("INTRO_STINGER_MS", "4500"))      # audible bumper (no voice)
INTRO_BED_MS = int(os.getenv("INTRO_BED_MS", "6500"))              # bed under first host line
INTRO_BED_FADE_OUT_MS = int(os.getenv("INTRO_BED_FADE_OUT_MS", "1800"))
SEGMENT_BED_MS = int(os.getenv("SEGMENT_BED_MS", "1800"))
SEGMENT_BED_FADE_OUT_MS = int(os.getenv("SEGMENT_BED_FADE_OUT_MS", "700"))

OUTRO_MS = int(os.getenv("OUTRO_MS", "12000"))
TRANSITION_MS = int(os.getenv("TRANSITION_MS", "1600"))

STINGER_TARGET_DBFS = float(os.getenv("STINGER_TARGET_DBFS", "-18.0"))
OUTRO_TARGET_DBFS = float(os.getenv("OUTRO_TARGET_DBFS", "-16.5"))

INTRO_FADE_IN_MS = int(os.getenv("INTRO_FADE_IN_MS", "120"))
INTRO_FADE_OUT_MS = int(os.getenv("INTRO_FADE_OUT_MS", "900"))

OUTRO_FADE_IN_MS = int(os.getenv("OUTRO_FADE_IN_MS", "250"))
OUTRO_FADE_OUT_MS = int(os.getenv("OUTRO_FADE_OUT_MS", "1800"))

TRANSITION_FADE_IN_MS = int(os.getenv("TRANSITION_FADE_IN_MS", "120"))
TRANSITION_FADE_OUT_MS = int(os.getenv("TRANSITION_FADE_OUT_MS", "350"))

CROSSFADE_MS = int(os.getenv("CROSSFADE_MS", "0"))  # 40–80 if desired

# Ducking parameters
MUSIC_TARGET_DBFS = float(os.getenv("MUSIC_TARGET_DBFS", "-27.0"))
SPONSOR_BED_TARGET_DBFS = float(os.getenv("SPONSOR_BED_TARGET_DBFS", "-24.0"))
SPONSOR_BED_DUCK_DB = float(os.getenv("SPONSOR_BED_DUCK_DB", "10.0"))
DUCK_THRESHOLD_DBFS = float(os.getenv("DUCK_THRESHOLD_DBFS", "-34.0"))
DUCK_AMOUNT_DB = float(os.getenv("DUCK_AMOUNT_DB", "14.0"))
DUCK_WINDOW_MS = int(os.getenv("DUCK_WINDOW_MS", "40"))

# ----------------------------
# QUALITY GATES
# ----------------------------
MIN_COLD_OPEN_LINES = int(os.getenv("MIN_COLD_OPEN_LINES", "6"))
MIN_DIGITS_PER_SEGMENT = int(os.getenv("MIN_DIGITS_PER_SEGMENT", "12"))
MIN_DIGITS_PER_EPISODE = int(os.getenv("MIN_DIGITS_PER_EPISODE", "85"))
MIN_NUMERIC_BULLETS_PER_STORY = int(os.getenv("MIN_NUMERIC_BULLETS_PER_STORY", "2"))
FORWARDABLE_MIN_PER_EPISODE = int(os.getenv("FORWARDABLE_MIN_PER_EPISODE", "3"))
FORWARDABLE_PAUSE_MS = int(os.getenv("FORWARDABLE_PAUSE_MS", "240"))
INTER_TURN_SILENCE_MS = int(os.getenv("INTER_TURN_SILENCE_MS", "120"))
REACTION_PAUSE_MS = int(os.getenv("REACTION_PAUSE_MS", "190"))
MAX_CONSECUTIVE_SAME_SPEAKER_LINES = int(os.getenv("MAX_CONSECUTIVE_SAME_SPEAKER_LINES", "4"))
MAX_SPOKEN_WORDS_PER_LINE = int(os.getenv("MAX_SPOKEN_WORDS_PER_LINE", "56"))
MIN_INTERRUPTION_CUES_PER_SEGMENT = int(os.getenv("MIN_INTERRUPTION_CUES_PER_SEGMENT", "1"))
MIN_REACTION_CUES_PER_SEGMENT = int(os.getenv("MIN_REACTION_CUES_PER_SEGMENT", "2"))
MIN_ALEX_CONTROL_CUES_PER_SEGMENT = int(os.getenv("MIN_ALEX_CONTROL_CUES_PER_SEGMENT", "1"))

STRICT_EPISODE_FILENAME_RE = re.compile(r"^podcast_\d{4}-\d{2}-\d{2}\.mp3$")
EARLY_SIGNOFF_RE = re.compile(
    r"\b("
    r"see you tomorrow|see you next time|that's the show|that's all for today|"
    r"thanks for listening|until tomorrow|until next time|we'll be back tomorrow|"
    r"good night|signing off|that does it for us|before we go|final thought|that wraps it up|we're out|we are out|that's our show|that is our show"
    r")\b",
    re.IGNORECASE,
)

MONEY_RE = re.compile(r"(\$|€|£)\s?\d")
NUMERIC_TOKEN_RE = re.compile(r"(\d+(\.\d+)?%|\$?\d[\d,]*(\.\d+)?|\b\d{4}\b|\bQ[1-4]\b)", re.IGNORECASE)
SPEAKER_RE = re.compile(r"^(ALEX|JAMIE|RUFUS)\s*:\s*(.+)$", re.IGNORECASE)
INTERRUPTION_CUE_RE = re.compile(r"\b(?:wait|wait wait wait|hold on|hang on|stop|come on|no no|no,? that|sorry|one at a time|say that again|cut through it|look)\b", re.IGNORECASE)
REACTION_CUE_RE = re.compile(r"\[(?:laughs?|chuckles?|scoffs?|huffs?|sharp exhale|amused exhale|dry laugh|under[- ]the[- ]breath|incredulous pause|audible disbelief|mutters?|beat|pause)\]|\b(?:come on|seriously|no way|that'?s absurd|that is absurd|unbelievable|ridiculous)\b", re.IGNORECASE)
ALEX_CONTROL_CUE_RE = re.compile(r"^ALEX\s*:\s*(?:okay,? hold on|hold on|wait,? wait,? wait|stop\.|stop,|one at a time|jamie[—-]? hang on|rufus,? cut through it|no,? that'?s not the question|say that again)", re.IGNORECASE)

STALE_FUTURE_YEAR_RE = re.compile(
    r"\b(?:will|would|is expected to|are expected to|expected to|forecast(?:ed)? to|project(?:ed)? to|predicted to|set to|poised to|going to|on track to|scheduled to|could|should|may|might|can|likely to|by|through|into|before|over the next|later in|heading into)\b[^\n.!?]{0,100}\b(20\d{2})\b",
    re.IGNORECASE,
)
THELEDGR_NAME_RE = re.compile(r"\b(?:the ledger|theledgr)\b", re.IGNORECASE)
THELEDGR_URL_RE = re.compile(r"t[- ]?h[- ]?e[- ]?l[- ]?e[- ]?d[- ]?g[- ]?r\s+dot\s+i[- ]?o", re.IGNORECASE)
SOFT_SEGMENT_END_RE = re.compile(
    r"\b(?:bottom line|the takeaway(?: here)?|that'?s the takeaway|we'?ll leave it there|that'?s where this lands|that'?s what this means|that'?s the thing|we'?ll see|we shall see|time will tell|that does it for this one|that closes it out)\b",
    re.IGNORECASE,
)

ENTITY_ALIAS_GROUPS: Dict[str, Tuple[str, ...]] = {
    "microsoft": ("microsoft", "copilot", "power apps", "power platform", "azure", "d365", "dynamics 365"),
    "openai": ("openai", "chatgpt", "gpt-4", "gpt 4", "gpt-5", "gpt 5", "sora"),
    "anthropic": ("anthropic", "claude", "mythos"),
    "google": ("google", "gemini", "deepmind", "alphabet"),
    "meta": ("meta", "llama", "facebook"),
    "amazon": ("amazon", "aws", "bedrock"),
    "nvidia": ("nvidia", "blackwell", "cuda"),
    "apple": ("apple",),
    "tesla": ("tesla", "x.ai", "xai", "grok"),
    "perplexity": ("perplexity",),
    "notion": ("notion",),
    "canva": ("canva",),
}

MIN_MP3_BYTES_FEED = int(os.getenv("MIN_MP3_BYTES_FEED", "200000"))
EPISODE_META_MAX_TITLE = int(os.getenv("EPISODE_META_MAX_TITLE", "110"))
APPEND_DATE_TO_TITLE = os.getenv("APPEND_DATE_TO_TITLE", "false").strip().lower() in ("1","true","yes")
FORCE_INDIVIDUAL_RUFUS_LINES = os.getenv("FORCE_INDIVIDUAL_RUFUS_LINES", "true").strip().lower() in ("1","true","yes")

# Virality heuristics
VIRAL_KEYWORDS = [
    "leak", "leaked", "whistleblower", "lawsuit", "sues", "ban", "banned", "crackdown", "investigation",
    "antitrust", "fraud", "hack", "breach", "ransomware", "exploit", "backdoor", "spy", "surveillance",
    "layoffs", "fired", "strike", "walkout", "shutdown", "collapse", "panic", "boycott",
    "copycat", "stolen", "copyright", "plagiarism", "deepfake", "election", "misinformation",
    "warning", "urgent", "emergency", "death", "injury", "safety", "weapon", "military",
]
VIRAL_BRANDS = [
    "openai", "anthropic", "nvidia", "microsoft", "google", "deepmind", "meta", "apple",
    "tesla", "amazon", "tiktok", "bytedance", "x", "twitter", "samsung", "intel",
]

FORWARDABLE_HINTS = {
    "why", "because", "means", "consequence", "tomorrow", "next", "market", "security",
    "regulation", "chip", "gpu", "enterprise", "career", "nobody", "everyone", "wins",
    "loses", "caught", "ban", "breaks", "risk", "signal", "pricing", "power",
}

FORWARDABLE_CONSEQUENCE_HINTS = {
    "because", "means", "therefore", "next", "tomorrow", "risk", "consequence", "pressure",
    "security", "regulation", "lawsuit", "exposed", "revealed", "changes", "shift", "power",
    "supply chain", "pricing", "margin", "care", "diagnosis", "agent", "code", "developers",
}

FORWARDABLE_SHOCK_HINTS = {
    "accidentally", "leak", "leaked", "ban", "banned", "caught", "breaks", "fails", "wrong",
    "panic", "warning", "stolen", "exposed", "harder", "monopoly", "vulnerable", "unsafe",
}

MAJOR_HASHTAG_ALLOWLIST = {
    "openai": "#OpenAI", "anthropic": "#Anthropic", "claude": "#Claude", "google": "#Google",
    "gemini": "#Gemini", "meta": "#Meta", "microsoft": "#Microsoft", "nvidia": "#NVIDIA",
    "cursor": "#Cursor", "copilot": "#Copilot", "health": "#HealthAI", "healthcare": "#HealthAI",
    "agents": "#AIAgents", "agent": "#AIAgents", "code": "#AICode", "coding": "#AICode",
    "tools": "#AITools", "security": "#AISecurity",
}

# ----------------------------
# LLM CLIENTS
# ----------------------------
openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
if not openai_key:
    raise RuntimeError("OPENAI_API_KEY is missing. Set it in GitHub Secrets / env.")
openai_client = OpenAI(api_key=openai_key)

gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
gemini_client = None
genai_types = None
if gemini_key:
    try:
        from google import genai as genai_new  # type: ignore
        from google.genai import types as genai_types  # type: ignore
        gemini_client = genai_new.Client(api_key=gemini_key)
    except Exception:
        gemini_client = None
        genai_types = None


# ----------------------------
# HELPERS
# ----------------------------
def _safe_print(msg: str) -> None:
    print(msg, flush=True)


def _has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _run(cmd: List[str], fail_ok: bool = False) -> int:
    try:
        subprocess.run(cmd, check=True)
        return 0
    except subprocess.CalledProcessError as e:
        if fail_ok:
            return e.returncode
        raise


def _resolve_audio_asset(primary: Path, fallback: Optional[Path] = None) -> Optional[Path]:
    if primary.exists():
        return primary
    if fallback is not None and fallback.exists():
        return fallback
    return None


def _require_intro_outro_if_needed(
    intro_asset: Optional[Path] = None,
    outro_asset: Optional[Path] = None,
    transition_asset: Optional[Path] = None,
) -> None:
    intro_asset = intro_asset if intro_asset is not None else _resolve_audio_asset(INTRO_PATH, BRANDKIT_SFX_DIR / "intro_sting_brand.mp3")
    outro_asset = outro_asset if outro_asset is not None else _resolve_audio_asset(OUTRO_PATH, BRANDKIT_SFX_DIR / "outro_theme_brand.mp3")
    transition_asset = transition_asset if transition_asset is not None else _resolve_audio_asset(TRANSITION_PATH, BRANDKIT_SFX_DIR / "segment_transition_brand.mp3")

    if REQUIRE_INTRO_OUTRO and intro_asset is None:
        raise RuntimeError("No intro asset found. Provide intro.mp3 or allow brandkit intro fallback.")
    if REQUIRE_INTRO_OUTRO and outro_asset is None:
        raise RuntimeError("No outro asset found. Provide outro.mp3 or allow brandkit outro fallback.")
    if REQUIRE_TRANSITIONS and transition_asset is None:
        raise RuntimeError("No transition asset found. Provide transition.mp3 or allow brandkit transition fallback.")


# ----------------------------
# AUDIO UTILITIES
# ----------------------------
def match_level(seg: AudioSegment, target_dbfs: float = -18.0) -> AudioSegment:
    if seg.dBFS == float("-inf"):
        return seg
    return seg.apply_gain(target_dbfs - seg.dBFS)


def _pad_to_length(seg: AudioSegment, length_ms: int) -> AudioSegment:
    if len(seg) >= length_ms:
        return seg[:length_ms]
    return seg + AudioSegment.silent(duration=(length_ms - len(seg)))


def duck_music_under_voice(
    voice: AudioSegment,
    music: AudioSegment,
    threshold_dbfs: float = -34.0,
    duck_db: float = 12.0,
    window_ms: int = 40,
) -> AudioSegment:
    voice = voice if voice.channels == 2 else voice.set_channels(2)
    music = music if music.channels == 2 else music.set_channels(2)

    length_ms = len(voice)
    music = _pad_to_length(music, length_ms)

    out_music = AudioSegment.empty()
    for i in range(0, length_ms, window_ms):
        v = voice[i:i + window_ms]
        m = music[i:i + window_ms]
        if v.dBFS != float("-inf") and v.dBFS > threshold_dbfs:
            m = m.apply_gain(-duck_db)
        out_music += m

    return out_music.overlay(voice)


def load_stinger(path: Path, ms: int, target_dbfs: float, fade_in_ms: int, fade_out_ms: int) -> AudioSegment:
    seg = AudioSegment.from_file(path)
    if ms and ms > 0:
        seg = seg[:ms]
    seg = match_level(seg, target_dbfs=target_dbfs)
    if fade_in_ms and fade_in_ms > 0:
        seg = seg.fade_in(fade_in_ms)
    if fade_out_ms and fade_out_ms > 0:
        seg = seg.fade_out(fade_out_ms)
    return seg


def _lead_silence_ms(a: AudioSegment, thresh_db: float) -> int:
    ms = 0
    step = 10
    while ms < len(a):
        chunk = a[ms:ms + step]
        if chunk.dBFS > thresh_db:
            return ms
        ms += step
    return ms


def trim_silence(seg: AudioSegment, leading_ms: int = 60, trailing_ms: int = 140, thresh_db: float = -45.0) -> AudioSegment:
    if len(seg) < 40:
        return seg
    # Retain a small safety margin, rather than removing only that margin and
    # leaving arbitrarily long provider-generated silence between speakers.
    start = max(0, _lead_silence_ms(seg, thresh_db=thresh_db) - leading_ms)
    end = max(0, _lead_silence_ms(seg.reverse(), thresh_db=thresh_db) - trailing_ms)
    if len(seg) <= (start + end + 10):
        return seg
    return seg[start:len(seg) - end]


def post_process_tts_mp3(path: Path) -> None:
    try:
        clip = AudioSegment.from_file(path)
        clip = trim_silence(
            clip,
            leading_ms=TRIM_LEADING_MS,
            trailing_ms=TRIM_TRAILING_MS,
            thresh_db=TRIM_THRESH_DB,
        )
        if TAIL_PAD_MS > 0:
            clip = clip + AudioSegment.silent(duration=TAIL_PAD_MS)
        clip.export(path, format="mp3", bitrate=SEGMENT_EXPORT_BITRATE)
    except Exception as e:
        _safe_print(f"    ⚠️ Post-process failed for {path.name}: {e}")


def master_final_audio_ffmpeg(in_path: Path, out_path: Path) -> None:
    if not _has_ffmpeg():
        raise RuntimeError("ffmpeg not found; required for final mastering.")
    compressor_threshold = os.getenv("MASTER_COMPRESSOR_THRESHOLD", "-16dB")
    compressor_ratio = os.getenv("MASTER_COMPRESSOR_RATIO", "2.2")
    compressor_attack = os.getenv("MASTER_COMPRESSOR_ATTACK", "18")
    compressor_release = os.getenv("MASTER_COMPRESSOR_RELEASE", "180")
    compressor_makeup = os.getenv("MASTER_COMPRESSOR_MAKEUP", "2.5")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(in_path),
        "-af",
        f"acompressor=threshold={compressor_threshold}:ratio={compressor_ratio}:"
        f"attack={compressor_attack}:release={compressor_release}:makeup={compressor_makeup},"
        "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        str(out_path),
    ]
    _run(cmd)


# ----------------------------
# SIDECAR META
# ----------------------------
def _date_from_episode_filename(name: str) -> Optional[str]:
    m = re.search(r"podcast_(\d{4}-\d{2}-\d{2})\.mp3$", name or "")
    return m.group(1) if m else None


def _sidecar_meta_path_for_date(date_str: str) -> Path:
    return AUDIO_DIR / f"podcast_{date_str}.json"


def _load_sidecar_meta_for_date(date_str: str) -> Dict[str, str]:
    p = _sidecar_meta_path_for_date(date_str)
    if not p.exists():
        return {}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
        return j if isinstance(j, dict) else {}
    except Exception:
        return {}


def _write_sidecar_meta_for_date(date_str: str, title: str, description: str) -> Path:
    p = _sidecar_meta_path_for_date(date_str)
    payload = {"title": (title or "").strip(), "description": (description or "").strip()}
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


# ----------------------------
# LLM HELPERS
# ----------------------------
def _gemini_candidate_models() -> List[str]:
    env_model = os.getenv("GEMINI_MODEL", "").strip()
    models: List[str] = []
    if env_model:
        models.append(env_model)
    models += ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash"]
    seen = set()
    out: List[str] = []
    for m in models:
        if m and m not in seen:
            out.append(m)
            seen.add(m)
    return out


def _extract_json_object(raw: str) -> Optional[dict]:
    if not raw:
        return None
    raw = raw.strip()
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    raw2 = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE).strip()
    raw2 = re.sub(r"\s*```$", "", raw2).strip()
    try:
        obj = json.loads(raw2)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass

    m = re.search(r"(\{.*\})", raw2, flags=re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(1))
        if isinstance(obj, dict):
            return obj
    except Exception:
        return None
    return None



def _json_safe_text(value, max_chars: int = 120000) -> str:
    """
    Force arbitrary prompt content into a JSON-safe UTF-8 string.
    This strips control chars, bad surrogates, and weird payload artifacts
    that can break OpenAI chat.completions.create().
    """
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            text = str(value)

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Keep tabs/newlines; drop most other control chars
    text = "".join(
        ch for ch in text
        if ch == "\n" or ch == "\t" or ord(ch) >= 32
    )

    # Remove invalid unicode safely
    text = text.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")

    # Collapse runaway blank lines
    text = re.sub(r"\n{4,}", "\n\n\n", text)

    if len(text) > max_chars:
        text = text[:max_chars]

    return text.strip()



def generate_text(
    prompt,
    temperature: float = 0.7,
    max_tokens: int = 1600,
    system_prompt: str | None = None,
    model: str | None = None,
) -> str:
    """
    Safe wrapper for OpenAI text generation.
    Cleans prompt/system text so malformed RSS/news characters do not break the
    JSON request body sent by the OpenAI Python client.
    """
    chosen_model = (
        model
        or os.getenv("OPENAI_TEXT_MODEL")
        or os.getenv("OPENAI_MODEL")
        or OPENAI_CHAT_MODEL
    )

    safe_system = _json_safe_text(
        system_prompt
        or "You are writing polished, natural spoken-word podcast dialogue."
    )
    safe_prompt = _json_safe_text(prompt)

    last_err = None

    for attempt in range(1, 4):
        try:
            resp = openai_client.chat.completions.create(
                model=chosen_model,
                messages=[
                    {"role": "system", "content": safe_system},
                    {"role": "user", "content": safe_prompt},
                ],
                temperature=float(temperature),
                max_tokens=int(max_tokens),
            )

            content = resp.choices[0].message.content or ""
            return _json_safe_text(content, max_chars=200000)

        except Exception as e:
            last_err = e
            err_text = str(e).lower()

            # JSON-body corruption hard retry
            if "could not parse the json body" in err_text:
                safe_prompt = _json_safe_text(safe_prompt, max_chars=80000)
                safe_prompt = safe_prompt.replace("\\", " ")
                safe_prompt = safe_prompt.replace("\x00", " ")
                safe_prompt = re.sub(r"[^\S\n\t]+", " ", safe_prompt)
                safe_prompt = re.sub(r"\n{3,}", "\n\n", safe_prompt).strip()

                safe_system = _json_safe_text(safe_system, max_chars=8000)

                time.sleep(1.25 * attempt)
                continue

            # Generic retry
            time.sleep(1.25 * attempt)

    raise RuntimeError(f"generate_text failed after 3 attempts: {last_err}")


def _digit_count(s: str) -> int:
    return len(re.findall(r"\d", s or ""))


def _numeric_score(s: str) -> int:
    if not s:
        return 0
    s2 = s.lower()
    score = 0
    score += 3 * _digit_count(s2)
    if "$" in s2 or "€" in s2 or "£" in s2:
        score += 25
    if "%" in s2:
        score += 15
    for w, pts in [("billion", 18), ("million", 14), ("bn", 14), ("ipo", 10), ("funding", 10), ("valuation", 10)]:
        if w in s2:
            score += pts
    return score


def _virality_score(title: str, summary: str) -> int:
    blob = f"{title or ''} {summary or ''}".lower()
    score = 0
    for kw in VIRAL_KEYWORDS:
        if kw in blob:
            score += 10
    for b in VIRAL_BRANDS:
        if b in blob:
            score += 6
    if "!" in (title or ""):
        score += 6
    if "?" in (title or ""):
        score += 4
    return score


def _parse_published_to_dt(published: str) -> Optional[datetime.datetime]:
    if not published:
        return None
    s = published.strip()
    try:
        dt = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except Exception:
        pass
    try:
        dt2 = datetime.datetime.strptime(s[:25], "%a, %d %b %Y %H:%M:%S")
        return dt2.replace(tzinfo=datetime.timezone.utc)
    except Exception:
        return None


def _recency_boost(published: str) -> int:
    dt = _parse_published_to_dt(published)
    if not dt:
        return 0
    now = datetime.datetime.now(datetime.timezone.utc)
    age_hours = max(0.0, (now - dt).total_seconds() / 3600.0)
    if age_hours <= 6:
        return 35
    if age_hours <= 12:
        return 20
    if age_hours <= 26:
        return 10
    if age_hours <= 48:
        return 4
    return 0


def _combined_story_score(item: Dict[str, str]) -> int:
    title = item.get("title") or ""
    summary = item.get("summary") or ""
    published = item.get("published") or ""
    return _numeric_score(title + " " + summary) + _virality_score(title, summary) + _recency_boost(published)


def _strip_html(s: str) -> str:
    if not s:
        return ""
    soup = BeautifulSoup(s, "html.parser")
    txt = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", txt).strip()


def _split_headline_publisher(title: str) -> Tuple[str, str]:
    if not title:
        return "", ""
    parts = [p.strip() for p in title.split(" - ") if p.strip()]
    if len(parts) >= 2:
        return " - ".join(parts[:-1]).strip(), parts[-1].strip()
    return title.strip(), ""


def _published_iso_from_entry(entry) -> str:
    try:
        tt = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
        if tt:
            dt = datetime.datetime(*tt[:6], tzinfo=datetime.timezone.utc)
            return dt.isoformat()
    except Exception:
        pass
    try:
        s = (getattr(entry, "published", "") or getattr(entry, "updated", "") or "").strip()
        return s[:64]
    except Exception:
        return ""


# ----------------------------
# NEWS INTEL (RSS)
# ----------------------------
GOOGLE_NEWS_RSS: List[Tuple[str, str]] = [
    # 1) AI Topline / biggest stories
    ("topline", "https://news.google.com/rss/search?q=(AI%20OR%20%22artificial%20intelligence%22%20OR%20OpenAI%20OR%20Anthropic%20OR%20Google%20Gemini%20OR%20Meta%20AI%20OR%20Nvidia)%20(funding%20OR%20lawsuit%20OR%20ban%20OR%20leak%20OR%20security%20OR%20chips%20OR%20datacenter%20OR%20launch%20OR%20deal%20OR%20earnings)%20when:3d&hl=en-US&gl=US&ceid=US:en"),
    ("topline", "https://news.google.com/rss/search?q=(OpenAI%20OR%20Anthropic%20OR%20Google%20DeepMind%20OR%20Meta%20OR%20Microsoft%20OR%20Nvidia)%20(AI%20OR%20agentic%20OR%20LLM)%20when:3d&hl=en-US&gl=US&ceid=US:en"),

    # 2) Health AI
    ("health_ai", "https://news.google.com/rss/search?q=(AI%20OR%20generative%20AI%20OR%20LLM)%20(healthcare%20OR%20health%20OR%20hospital%20OR%20clinical%20OR%20diagnostic%20OR%20payer%20OR%20provider%20OR%20EHR%20OR%20FDA)%20when:5d&hl=en-US&gl=US&ceid=US:en"),
    ("health_ai", "https://news.google.com/rss/search?q=(AI%20OR%20machine%20learning)%20(medical%20OR%20clinical%20OR%20hospital%20OR%20pharma%20OR%20radiology%20OR%20diagnosis)%20when:5d&hl=en-US&gl=US&ceid=US:en"),

    # 3) AI Tools
    ("ai_tools", "https://news.google.com/rss/search?q=(AI%20tool%20OR%20AI%20assistant%20OR%20copilot%20OR%20workflow%20OR%20API%20OR%20launch)%20(review%20OR%20release%20OR%20benchmark%20OR%20feature%20OR%20pricing)%20when:4d&hl=en-US&gl=US&ceid=US:en"),
    ("ai_tools", "https://news.google.com/rss/search?q=(OpenAI%20OR%20Anthropic%20OR%20Google%20Gemini%20OR%20Perplexity%20OR%20Notion%20OR%20Canva)%20(tool%20OR%20assistant%20OR%20platform%20OR%20workflow)%20when:4d&hl=en-US&gl=US&ceid=US:en"),

    # 4) AI Code
    ("ai_code", "https://news.google.com/rss/search?q=(AI%20coding%20OR%20code%20assistant%20OR%20Copilot%20OR%20Cursor%20OR%20Windsurf%20OR%20repo%20OR%20developer)%20(benchmark%20OR%20bug%20OR%20launch%20OR%20agent%20OR%20security%20OR%20failure)%20when:4d&hl=en-US&gl=US&ceid=US:en"),
    ("ai_code", "https://news.google.com/rss/search?q=(developer%20OR%20engineering%20OR%20repo%20OR%20GitHub)%20(AI%20coding%20OR%20code%20agent%20OR%20Copilot%20OR%20Cursor)%20when:4d&hl=en-US&gl=US&ceid=US:en"),

    # 5) AI Agents
    ("ai_agents", "https://news.google.com/rss/search?q=(AI%20agent%20OR%20agentic%20AI%20OR%20autonomous%20agent%20OR%20multi-agent%20OR%20orchestration)%20(use%20case%20OR%20security%20OR%20deployment%20OR%20failure%20OR%20launch)%20when:4d&hl=en-US&gl=US&ceid=US:en"),
    ("ai_agents", "https://news.google.com/rss/search?q=(OpenAI%20OR%20Anthropic%20OR%20Google%20OR%20Meta)%20(agent%20OR%20agentic%20OR%20swarm%20OR%20orchestration)%20when:4d&hl=en-US&gl=US&ceid=US:en"),
]

VERTICAL_ORDER = ["topline", "health_ai", "ai_tools", "ai_code", "ai_agents"]
VERTICAL_FLEX_ORDER = ["ai_agents", "ai_code", "ai_tools", "topline", "health_ai"]
VERTICAL_LABELS = {
    "topline": "AI Topline",
    "health_ai": "Health AI",
    "ai_tools": "AI Tools",
    "ai_code": "AI Code",
    "ai_agents": "AI Agents",
}


DESK_CONTEXT_PER_VERTICAL = int(os.getenv("DESK_CONTEXT_PER_VERTICAL", "7"))
DESK_SHORTLIST_PER_VERTICAL = int(os.getenv("DESK_SHORTLIST_PER_VERTICAL", "3"))
DESK_MIN_WINNERS = int(os.getenv("DESK_MIN_WINNERS", "5"))
STORY_BUCKET_CAP = int(os.getenv("STORY_BUCKET_CAP", "5"))


def fetch_rss_items(max_per_feed: int = 10) -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []
    headers = {"User-Agent": "Mozilla/5.0 (AI Edge Bot; +https://github.com/aisimplify333/Daily-ai-News)"}
    for label, url in GOOGLE_NEWS_RSS:
        try:
            r = requests.get(url, headers=headers, timeout=20)
            r.raise_for_status()
            feed = feedparser.parse(r.content)
            for entry in (feed.entries or [])[:max_per_feed]:
                raw_title = (getattr(entry, "title", "") or "").strip()
                title, publisher = _split_headline_publisher(raw_title)
                link = (getattr(entry, "link", "") or "").strip()
                summary = _strip_html(getattr(entry, "summary", "") or "")[:700]
                published = _published_iso_from_entry(entry)
                if title and link:
                    items.append(
                        {
                            "bucket": label,
                            "title": title,
                            "publisher": publisher,
                            "published": published,
                            "link": link,
                            "summary": summary,
                        }
                    )
        except Exception as e:
            _safe_print(f"    ⚠️ RSS fetch failed ({label}): {e}")

    seen = set()
    deduped: List[Dict[str, str]] = []
    for x in items:
        key = re.sub(r"\s+", " ", (x.get("title") or "").lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(x)
    return deduped


@lru_cache(maxsize=128)
def _resolve_final_url(url: str) -> str:
    if not url:
        return url
    headers = {"User-Agent": "Mozilla/5.0 (AI Edge Bot)"}
    try:
        r = requests.get(url, headers=headers, timeout=12, allow_redirects=True, stream=True)
        r.close()
        return r.url or url
    except Exception:
        return url


@lru_cache(maxsize=128)
def fetch_url_preview(url: str, max_chars: int = 3800) -> str:
    if not url:
        return ""
    headers = {"User-Agent": "Mozilla/5.0 (AI Edge Bot)"}
    try:
        final_url = _resolve_final_url(url)
        r = requests.get(final_url, headers=headers, timeout=18)
        r.raise_for_status()

        ctype = (r.headers.get("Content-Type") or "").lower()
        if "text/html" not in ctype and "application/xhtml" not in ctype:
            return ""

        html = r.text or ""
        soup = BeautifulSoup(html, "html.parser")
        for t in soup(["script", "style", "noscript"]):
            t.decompose()

        meta_desc = ""
        for key in [("name", "description"), ("property", "og:description"), ("name", "twitter:description")]:
            tag = soup.find("meta", attrs={key[0]: key[1]})
            if tag and tag.get("content"):
                meta_desc = (tag.get("content") or "").strip()
                if meta_desc:
                    break

        base = soup.find("article") or soup.body or soup

        chunks: List[str] = []
        if meta_desc:
            chunks.append(meta_desc)

        for h in base.find_all(["h1", "h2", "h3"]):
            txt = h.get_text(" ", strip=True)
            if txt and 20 <= len(txt) <= 180:
                chunks.append(txt)
            if len(chunks) >= 10:
                break

        paras: List[str] = []
        for p in base.find_all("p"):
            txt = p.get_text(" ", strip=True)
            if txt and len(txt) > 40:
                paras.append(txt)
            if len(paras) >= 10:
                break
        chunks.extend(paras)

        lis: List[str] = []
        for li in base.find_all("li"):
            txt = li.get_text(" ", strip=True)
            if txt and 20 <= len(txt) <= 200:
                if NUMERIC_TOKEN_RE.search(txt) or MONEY_RE.search(txt):
                    lis.append(txt)
            if len(lis) >= 10:
                break
        chunks.extend(lis)

        preview = " ".join(chunks)
        preview = re.sub(r"\s+", " ", preview).strip()
        return preview[:max_chars]
    except Exception:
        return ""


# ----------------------------
# SPONSORS / STORIES
# ----------------------------
def _sponsors_look_legacy(sponsors: List[Dict[str, str]]) -> bool:
    blob = json.dumps(sponsors, ensure_ascii=False).lower()
    legacy_markers = [
        "aisimplify333@",
        "sponsor the ai edge",
        "sponsor this show",
        "email aisimplify333",
    ]
    return any(m in blob for m in legacy_markers)


def load_sponsors() -> List[Dict[str, str]]:
    sponsors: Optional[List[Dict[str, str]]] = None
    if SPONSORS_PATH.exists():
        try:
            data = json.loads(SPONSORS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                sponsors = data
            elif isinstance(data, dict) and "sponsors" in data and isinstance(data["sponsors"], list):
                sponsors = data["sponsors"]
        except Exception:
            sponsors = None

    if sponsors:
        cleaned: List[Dict[str, str]] = []
        for s in sponsors:
            if not isinstance(s, dict):
                continue
            cleaned.append(
                {
                    "name": str(s.get("name", "")).strip(),
                    "tagline": str(s.get("tagline", "")).strip(),
                    "cta": str(s.get("cta", "")).strip(),
                }
            )
        if cleaned and not _sponsors_look_legacy(cleaned):
            return cleaned[:3]

    return [dict(x) for x in THELEDGR_DEFAULT_SPONSORS]



def _clean_fact_bullet(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return ""
    noise_patterns = [
        r"Comprehensive up-to-date news coverage, aggregated from sources all over the world by Google News\.?$",
        r"\bGoogle News\b",
        r"\baggregated from sources all over the world\b",
    ]
    for pat in noise_patterns:
        t = re.sub(pat, "", t, flags=re.IGNORECASE).strip(" -;:.")
    return re.sub(r"\s+", " ", t).strip()

def _fact_bullet_is_usable(text: str) -> bool:
    t = _clean_fact_bullet(text)
    if not t:
        return False
    if len(t) < 18:
        return False
    if "comprehensive up-to-date news coverage" in t.lower():
        return False
    return True

def _extract_numeric_sentences(text: str, max_items: int = 6) -> List[str]:
    if not text:
        return []
    sents = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text).strip())
    hits: List[str] = []
    for s in sents:
        s2 = _clean_fact_bullet(s)
        if not _fact_bullet_is_usable(s2):
            continue
        if NUMERIC_TOKEN_RE.search(s2):
            if 26 <= len(s2) <= 220:
                hits.append(s2)
        if len(hits) >= max_items:
            break
    out: List[str] = []
    seen = set()
    for h in hits:
        key = h.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    return out[:max_items]


def enrich_stories_with_data(stories: List[Dict[str, str]]) -> List[Dict[str, str]]:
    enriched: List[Dict[str, str]] = []
    for s in stories:
        url = (s.get("source_url") or "").strip()
        rss_summary = (s.get("rss_summary") or "").strip()
        publisher = (s.get("publisher") or "").strip()
        published = (s.get("published") or "").strip()
        preview = fetch_url_preview(url, max_chars=3800)

        prompt = f"""
You are extracting HARD FACTS for a daily AI news podcast. Do NOT invent numbers.
Only use numbers/dates/amounts that appear in the provided snippets.

Return ONLY valid JSON (no markdown):
{{
  "why_shocking": "1-2 sentences, urgent, grounded in snippet facts",
  "data_points": ["3-6 bullets. Each bullet MUST include at least one explicit number/date/amount from snippets. If truly none exist, write: 'No explicit figures in snippet.'"],
  "key_entities": ["2-8 proper nouns from snippets"]
}}

Publisher: {publisher}
Published: {published}
URL: {url}

RSS Summary:
{rss_summary}

Article Preview:
{preview}
""".strip()

        raw = generate_text(prompt, temperature=0.20, max_tokens=900)
        j = _extract_json_object(raw) or {}

        dp = j.get("data_points") if isinstance(j.get("data_points"), list) else []
        dp = [_clean_fact_bullet(str(x)) for x in dp if str(x).strip()]
        dp = [x for x in dp if _fact_bullet_is_usable(x)][:8]

        strong_dp = [b for b in dp if NUMERIC_TOKEN_RE.search(b)]
        if len(strong_dp) < MIN_NUMERIC_BULLETS_PER_STORY:
            extracted = _extract_numeric_sentences((rss_summary + " " + preview).strip(), max_items=8)
            dp = []
            seen_dp = set()
            for bullet in (strong_dp + extracted):
                bullet = _clean_fact_bullet(bullet)
                key = bullet.lower()
                if not bullet or key in seen_dp:
                    continue
                seen_dp.add(key)
                dp.append(bullet)
            dp = dp[:6]

        if not dp:
            pub_bullet = _clean_fact_bullet(f"Published on {published[:10]}." if published else "")
            dp = [pub_bullet] if pub_bullet else ["No explicit figures in snippet."]

        why = (j.get("why_shocking") or s.get("why_shocking") or "").strip()
        if not why:
            why = (rss_summary[:240] or "High-stakes implications—details evolving.").strip()

        s2 = dict(s)
        s2["why_shocking"] = why
        s2["data_points"] = dp[:6]
        s2["key_entities"] = j.get("key_entities") if isinstance(j.get("key_entities"), list) else []
        enriched.append(s2)

    return enriched



def _normalize_vertical_bucket(bucket: str) -> str:
    b = (bucket or "").strip().lower()
    if b in VERTICAL_LABELS:
        return b
    aliases = {
        "top line": "topline",
        "health": "health_ai",
        "healthcare": "health_ai",
        "tools": "ai_tools",
        "code": "ai_code",
        "coding": "ai_code",
        "agents": "ai_agents",
        "agent": "ai_agents",
    }
    return aliases.get(b, "topline")


def broaden_intel_pool() -> List[Dict[str, str]]:
    # Validated same-day recovery must not wait on unrelated RSS outages.
    if os.getenv("EPISODE_RECOVERY_DIR", "").strip():
        from episode_recovery import load_recovery
        recovery = load_recovery(production_date())
        if recovery:
            return [dict(story, title=story.get("headline", ""),
                         link=story.get("source_url", ""))
                    for story in recovery["stories"]]
    pool = fetch_rss_items(max_per_feed=12)
    if len(pool) < 20:
        pool = fetch_rss_items(max_per_feed=18)
    if len(pool) < 12:
        # one last broader pull using the same queries but higher per-feed depth
        pool = fetch_rss_items(max_per_feed=26)
    return pool


def _candidate_to_story(x: Dict[str, str]) -> Dict[str, str]:
    bucket = _normalize_vertical_bucket(x.get("bucket", ""))
    return {
        "headline": x.get("title", ""),
        "why_shocking": x.get("summary", ""),
        "data_points": _extract_numeric_sentences((x.get("summary", "") or ""), max_items=6) or ["Needs enrichment"],
        "angles": {"alex": "", "jamie": "", "rufus": ""},
        "source_url": x.get("link", ""),
        "publisher": x.get("publisher", ""),
        "published": x.get("published", ""),
        "rss_summary": x.get("summary", ""),
        "tomorrow_hook": "",
        "bucket": bucket,
    }



def _dedupe_story_list(stories: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen = set()
    for raw in stories:
        s = _coerce_story_record(dict(raw))
        headline = _story_display_headline(s)
        key = (s.get("source_url") or s.get("link") or "").strip().lower() or re.sub(r"\s+", " ", headline.lower())
        if not key or key in seen or not headline:
            continue
        seen.add(key)
        out.append(s)
    return _dedupe_story_families(out)

def _story_identity_key(item: Dict[str, str]) -> str:
    return (item.get("source_url") or item.get("link") or "").strip().lower() or re.sub(
        r"\s+", " ", (item.get("headline") or item.get("title") or "").strip().lower()
    )

def _story_breakdown(story: Dict[str, str]) -> Dict[str, float]:
    bd = story.get("score_breakdown") or {}
    return bd if isinstance(bd, dict) else {}

def _story_numeric_blob(story: Dict[str, str]) -> str:
    parts = [story.get("headline") or story.get("title") or "", story.get("why_shocking") or story.get("summary") or ""]
    parts.extend([str(x) for x in (story.get("data_points") or [])[:4]])
    return " ".join([p for p in parts if p])

def _editorial_impact_score(story: Dict[str, str]) -> float:
    bd = _story_breakdown(story)
    growth = float(story.get("growth_score") or 0.0)
    authority = float(bd.get("authority", 0.0))
    consequence = float(bd.get("forward_consequence", 0.0))
    numeric = float(bd.get("numeric_density", 0.0))
    clipability = float(bd.get("clipability", 0.0))
    recency = float(bd.get("recency", 0.0))
    cluster = float(story.get("cluster_size") or 0.0)
    publisher = (story.get("publisher") or "").lower()

    score = growth + (0.30 * authority) + (0.35 * consequence) + (0.18 * numeric) + (0.15 * clipability) + (0.08 * recency) + (0.05 * cluster)
    if any(x in publisher for x in ["bloomberg", "reuters", "wsj", "financial times", "ft"]):
        score += 6.0
    return round(score, 2)

def _candidate_quality_pass(item: Dict[str, str]) -> bool:
    bucket = _normalize_vertical_bucket(item.get("bucket", ""))
    bd = _story_breakdown(item)
    authority = float(bd.get("authority", 0.0))
    brand_fit = float(bd.get("brand_fit", 0.0))
    consequence = float(bd.get("forward_consequence", 0.0))
    numeric = float(bd.get("numeric_density", 0.0))
    recency = float(bd.get("recency", 0.0))
    publisher = (item.get("publisher") or "").lower()
    headline = (item.get("title") or item.get("headline") or "").lower()

    low_signal_publishers = ["openpr", "prnewswire", "globenewswire", "ein presswire", "accessnewswire"]
    if any(x in publisher for x in low_signal_publishers):
        return False
    if "market to reach usd" in headline or headline.endswith("to reach usd"):
        return False

    if bucket == "topline":
        return authority >= 60.0 and brand_fit >= 50.0
    if bucket == "health_ai":
        return authority >= 48.0 and brand_fit >= 42.0 and (consequence >= 12.0 or numeric >= 12.0)
    if bucket == "ai_code":
        return authority >= 48.0 and brand_fit >= 48.0 and (consequence >= 8.0 or numeric >= 8.0 or recency >= 35.0)
    if bucket == "ai_tools":
        return authority >= 45.0 and brand_fit >= 50.0
    if bucket == "ai_agents":
        return authority >= 50.0 and brand_fit >= 50.0
    return authority >= 45.0 and brand_fit >= 40.0


# ----------------------------
# v2.25 ARC ENGINE + RECEIPTS BOARD
# ----------------------------
AI_HEAT_TERMS = {
    "openai", "anthropic", "deepmind", "google deepmind", "nvidia", "meta ai", "llama",
    "frontier", "model", "benchmark", "inference", "gpu", "blackwell", "cuda",
    "chip", "chips", "compute", "datacenter", "data center", "safety", "regulation",
    "lawsuit", "antitrust", "fda", "clinical", "diagnosis", "developer", "github",
    "cursor", "copilot", "agent failure", "agent security", "breach", "exploit", "autonomous",
}

ROUTINE_ENTERPRISE_TERMS = {
    "generally available", "ga", "expands capabilities", "integration", "integrations", "workflow",
    "copilot studio", "power platform", "microsoft 365", "agent 365", "workspace",
    "announces", "introduces", "launches", "new feature", "preview", "availability",
}

MATERIAL_CONSEQUENCE_TERMS = {
    "lawsuit", "regulation", "regulator", "ban", "antitrust", "sec", "ftc", "fda",
    "security", "breach", "exploit", "vulnerability", "liability", "privacy", "patient",
    "hospital", "clinical", "diagnosis", "earnings", "revenue", "valuation", "funding",
    "billion", "million", "$", "%", "gpu", "chip", "datacenter", "data center",
    "benchmark", "model", "frontier", "openai", "anthropic", "deepmind", "nvidia",
    "developer", "github", "cursor", "job", "layoff", "market", "stock", "export",
}

BAD_MARKETING_OPENERS_RE = re.compile(
    r"^(yeah,?\s+and\s+speaking\s+of|absolutely\.?|massive,?\s+right\??|exactly,?\s+alex|first up,?|so,?\s+alex)",
    re.IGNORECASE,
)

BAD_TITLE_FRAGMENT_RE = re.compile(
    r"(\band\s*\||\bcomes\s*\||\bcomes\s+into\.?$|\band\.?$|\bor\.?$|\bwith\.?$|\binto\.?$|\bto\.?$|\|\s*what\s+(?:changes\s+next|it\s+means)\s*$)",
    re.IGNORECASE,
)


def _story_blob(item: Dict[str, str]) -> str:
    parts = [
        item.get("headline") or item.get("title") or "",
        item.get("why_shocking") or item.get("summary") or "",
        item.get("publisher") or "",
        " ".join([str(x) for x in (item.get("data_points") or [])[:6]]),
        " ".join([str(x) for x in (item.get("key_entities") or [])[:8]]),
    ]
    return " ".join([p for p in parts if p]).strip()



def _story_display_headline(story: Dict[str, str]) -> str:
    """Return the human headline regardless of whether the object is a raw candidate or enriched story."""
    return re.sub(r"\s+", " ", (story.get("headline") or story.get("title") or "").strip())


def _data_points_without_dates_only(story: Dict[str, str]) -> List[str]:
    raw = story.get("data_points") if isinstance(story.get("data_points"), list) else []
    out: List[str] = []
    for item in raw:
        t = re.sub(r"\s+", " ", str(item or "").strip())
        if not t:
            continue
        if re.fullmatch(r"Published on \d{4}-\d{2}-\d{2}\.?", t, flags=re.IGNORECASE):
            continue
        if "google news" in t.lower() and len(t) < 80:
            continue
        if "no explicit figures" in t.lower():
            continue
        out.append(t)
    return out


def _receipt_quality_score(story: Dict[str, str]) -> int:
    """Score whether Rufus/Jamie actually have receipts, not just a date."""
    points = _data_points_without_dates_only(story)
    blob = " ".join([
        _story_display_headline(story),
        story.get("why_shocking") or story.get("summary") or "",
        " ".join(points),
        story.get("publisher") or "",
    ])
    score = 0
    if points:
        score += min(3, len(points))
    if NUMERIC_TOKEN_RE.search(blob) or MONEY_RE.search(blob):
        score += 3
    if any(k in blob.lower() for k in ["lawsuit", "security", "vulnerability", "code execution", "regulation", "bank", "clinical", "patient", "developer", "benchmark", "earnings", "revenue"]):
        score += 2
    if story.get("publisher"):
        score += 1
    if len((story.get("why_shocking") or story.get("summary") or "")) >= 80:
        score += 1
    return score


def _story_family_tokens(story: Dict[str, str]) -> set[str]:
    blob = normalize_text(" ".join([
        _story_display_headline(story),
        story.get("why_shocking") or story.get("summary") or "",
        " ".join([str(x) for x in (story.get("key_entities") or [])[:8]]),
    ]))
    stop = {"the", "and", "with", "for", "from", "into", "about", "today", "launch", "launches", "announces", "building", "help", "helps", "using", "news", "google", "agentic"}
    toks = {t for t in blob.split() if len(t) >= 4 and t not in stop}
    # Force obvious duplicate families to collapse.
    if {"anthropic", "fis"} <= toks and ("bank" in toks or "banks" in toks or "financial" in toks or "crime" in toks or "crimes" in toks or "aml" in toks):
        return {"anthropic", "fis", "bank", "financial", "crime"}
    if "mcp" in toks and ("server" in toks or "servers" in toks):
        return {"mcp", "servers", "security", "agent"}
    return toks


def _story_family_overlap(a: Dict[str, str], b: Dict[str, str]) -> float:
    ta = _story_family_tokens(a)
    tb = _story_family_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def _dedupe_story_families(stories: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for story in stories:
        if not _story_display_headline(story):
            continue
        duplicate_idx = None
        for idx, kept in enumerate(out):
            if _story_family_overlap(story, kept) >= 0.62:
                duplicate_idx = idx
                break
        if duplicate_idx is None:
            out.append(story)
        else:
            # Keep the stronger sourced / receipt-rich version.
            if (_receipt_quality_score(story), _editorial_impact_score(story)) > (_receipt_quality_score(out[duplicate_idx]), _editorial_impact_score(out[duplicate_idx])):
                out[duplicate_idx] = story
    return out


def _coerce_story_record(item: Dict[str, str]) -> Dict[str, str]:
    """Convert raw growth-engine candidates into the enriched story shape used by the writer."""
    if item.get("headline") and item.get("source_url"):
        return item
    return _candidate_to_story(item)


def _hard_receipt_instruction(stories: List[Dict[str, str]]) -> str:
    thin = [s for s in stories[:5] if _receipt_quality_score(s) < 3]
    if not thin:
        return ""
    names = "; ".join([_story_display_headline(s) for s in thin[:3]])
    return (
        "RECEIPTS WARNING: Some stories have thin public snippets, not enough hard numbers. "
        f"Thin stories: {names}. Do not fake data. If the only hard fact is the publication date, say that plainly and pivot to incentives, liability, operator consequence, and what evidence is still missing. "
        "Rufus should call out thin receipts with dry wit instead of pretending the evidence is stronger than it is."
    )

def _ai_heat_score(item: Dict[str, str]) -> float:
    blob = _story_blob(item).lower()
    bd = _story_breakdown(item)
    heat = 0.0
    for term in AI_HEAT_TERMS:
        if term in blob:
            heat += 8.0
    for lab in ["openai", "anthropic", "deepmind", "nvidia", "meta ai"]:
        if lab in blob:
            heat += 18.0
    if re.search(r"(?:\$|€|£)\s?\d|\d+%|\b\d+(?:\.\d+)?\s*(?:million|billion|trillion|m|bn|b)\b", blob, flags=re.IGNORECASE):
        heat += 14.0
    heat += min(24.0, float(bd.get("forward_consequence", 0.0)) * 0.35)
    heat += min(16.0, float(bd.get("clipability", 0.0)) * 0.22)
    heat += min(10.0, float(bd.get("numeric_density", 0.0)) * 0.14)
    # Generic agent wording alone is no longer enough to lead.
    if "agent" in blob and not any(x in blob for x in ["security", "failure", "liability", "openai", "anthropic", "deepmind", "benchmark", "breach", "exploit"]):
        heat -= 10.0
    return round(max(0.0, min(100.0, heat)), 2)


def _is_routine_enterprise_update(item: Dict[str, str]) -> bool:
    blob = _story_blob(item).lower()
    routine_hits = sum(1 for term in ROUTINE_ENTERPRISE_TERMS if term in blob)
    consequence_hits = sum(1 for term in MATERIAL_CONSEQUENCE_TERMS if term in blob)
    return routine_hits >= 1 and consequence_hits < 2


def _recent_title_entities(limit: int = 7) -> List[str]:
    titles: List[str] = []
    # Prefer feed.xml because it includes the recent public titles Spotify sees.
    try:
        txt = FEED_XML_PATH.read_text(encoding="utf-8") if FEED_XML_PATH.exists() else ""
        titles.extend(re.findall(r"<item>.*?<title>(.*?)</title>", txt, flags=re.IGNORECASE | re.DOTALL))
    except Exception:
        pass
    try:
        meta = json.loads((BASE_DIR / "episode_metadata.json").read_text(encoding="utf-8"))
        if isinstance(meta, dict) and meta.get("title"):
            titles.insert(0, str(meta.get("title")))
    except Exception:
        pass
    entities: List[str] = []
    for title in titles[:limit]:
        low = re.sub(r"<.*?>", " ", title or "").lower()
        for canonical, aliases in ENTITY_ALIAS_GROUPS.items():
            if any(alias in low for alias in aliases):
                entities.append(canonical)
                break
    return entities


def _company_fatigue_counts(limit: int = 7) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for ent in _recent_title_entities(limit=limit):
        counts[ent] = counts.get(ent, 0) + 1
    return counts


def _company_fatigue_penalty(item: Dict[str, str], counts: Optional[Dict[str, int]] = None) -> float:
    counts = counts or _company_fatigue_counts()
    ent = _story_entity_key(item)
    count = counts.get(ent, 0)
    if not ent or count < 3:
        return 0.0
    # Exceptional AI heat can still lead; ordinary repetition cannot.
    heat = _ai_heat_score(item)
    if heat >= 78.0:
        return 0.0
    return 34.0 + (count - 3) * 8.0


def _competitive_story_score(item: Dict[str, str], previous_meta: Dict[str, object], selected: Optional[List[Dict[str, str]]] = None, fatigue_counts: Optional[Dict[str, int]] = None) -> float:
    selected = selected or []
    score = _editorial_impact_score(item)
    score += _ai_heat_score(item) * 0.72
    score -= _repeat_penalty(item, previous_meta)
    score -= _selection_penalty(item, selected)
    score -= _company_fatigue_penalty(item, fatigue_counts)
    if _is_routine_enterprise_update(item):
        score -= 32.0
    if _normalize_vertical_bucket(item.get("bucket", "")) in {"ai_code", "health_ai"}:
        score += 8.0
    return round(score, 2)


def _apply_competitive_editorial_order(candidates: List[Dict[str, str]], previous_meta: Dict[str, object], selected: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, str]]:
    fatigue_counts = _company_fatigue_counts()
    return sorted(
        [dict(x) for x in candidates],
        key=lambda x: _competitive_story_score(x, previous_meta, selected=selected, fatigue_counts=fatigue_counts),
        reverse=True,
    )


def _lead_gate_reason(item: Dict[str, str], fatigue_counts: Optional[Dict[str, int]] = None) -> str:
    if not item:
        return "missing"
    heat = _ai_heat_score(item)
    ent = _story_entity_key(item)
    fatigue = (fatigue_counts or _company_fatigue_counts()).get(ent, 0) if ent else 0
    if fatigue >= 3 and heat < 78.0:
        return f"company fatigue: {ent} appeared {fatigue} times in recent titles"
    if _is_routine_enterprise_update(item) and heat < 70.0:
        return "routine enterprise/product update without enough material consequence"
    if heat < 46.0:
        return f"AI heat too low ({heat})"
    return "qualified"



def _enforce_lead_story_gate(stories: List[Dict[str, str]], ranked_all: List[Dict[str, str]], previous_meta: Dict[str, object], date_str: str) -> List[Dict[str, str]]:
    if not stories:
        return stories
    fatigue_counts = _company_fatigue_counts()
    stories = _dedupe_story_families([_coerce_story_record(dict(s)) for s in stories])
    reason = _lead_gate_reason(stories[0], fatigue_counts)
    demotions: List[Dict[str, str]] = []
    if reason == "qualified" and _receipt_quality_score(stories[0]) >= 3:
        _write_story_slate_decision(date_str, stories, ranked_all, demotions, fatigue_counts)
        return stories
    original = dict(stories[0])
    if reason == "qualified":
        reason = f"lead receipts too thin ({_receipt_quality_score(original)}/10)"
    demotions.append({"headline": _story_display_headline(original), "reason": reason})
    current_keys = {_story_identity_key(s) for s in stories}
    replacement = None
    for cand in _apply_competitive_editorial_order(ranked_all, previous_meta, selected=[]):
        key = _story_identity_key(cand)
        if not key:
            continue
        coerced = _coerce_story_record(dict(cand))
        if _lead_gate_reason(coerced, fatigue_counts) == "qualified" and _receipt_quality_score(coerced) >= 3:
            try:
                coerced = enrich_stories_with_data([coerced])[0]
            except Exception:
                pass
            replacement = coerced
            break
    if replacement:
        rep_key = _story_identity_key(replacement)
        rest = [s for s in stories if _story_identity_key(s) != rep_key]
        out = _dedupe_story_families([replacement] + rest)
        # Fill from candidate pool without introducing story-family duplicates or raw blank candidates.
        for cand in _apply_competitive_editorial_order(ranked_all, previous_meta, selected=out):
            if len(out) >= 5:
                break
            coerced = _coerce_story_record(dict(cand))
            trial = _dedupe_story_families(out + [coerced])
            if len(trial) > len(out):
                out = trial
        _write_story_slate_decision(date_str, out, ranked_all, demotions, fatigue_counts)
        return out[:5]
    _write_story_slate_decision(date_str, stories, ranked_all, demotions, fatigue_counts)
    return stories[:5]

def _write_story_slate_decision(date_str: str, stories: List[Dict[str, str]], ranked_all: List[Dict[str, str]], demotions: List[Dict[str, str]], fatigue_counts: Dict[str, int]) -> None:
    try:
        payload = {
            "date": date_str,
            "model": "v2.25-arc-engine-receipts-board",
            "fatigue_counts_last_7_titles": fatigue_counts,
            "demotions": demotions,
            "selected_slate": [
                {
                    "rank": idx + 1,
                    "headline": s.get("headline") or s.get("title"),
                    "bucket": _normalize_vertical_bucket(s.get("bucket", "")),
                    "entity": _story_entity_key(s),
                    "ai_heat": _ai_heat_score(s),
                    "routine_enterprise_update": _is_routine_enterprise_update(s),
                    "lead_gate": _lead_gate_reason(s, fatigue_counts) if idx == 0 else "not-lead",
                    "editorial_score": _editorial_impact_score(s),
                    "growth_score": s.get("growth_score"),
                }
                for idx, s in enumerate(stories[:5])
            ],
            "candidate_snapshot": [
                {
                    "headline": x.get("title") or x.get("headline"),
                    "publisher": x.get("publisher"),
                    "bucket": x.get("bucket"),
                    "entity": _story_entity_key(x),
                    "ai_heat": _ai_heat_score(x),
                    "routine_enterprise_update": _is_routine_enterprise_update(x),
                    "competitive_score": _competitive_story_score(x, {}, selected=[]),
                }
                for x in ranked_all[:20]
            ],
        }
        STORY_SLATE_DECISION_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        _safe_print(f"    ⚠️ Could not write story_slate_decision.json: {e}")


def order_stories_for_episode(stories: List[Dict[str, str]]) -> List[Dict[str, str]]:
    if not stories:
        return []

    working = [dict(s) for s in stories]
    biggest = [s for s in working if str(s.get("story_role") or "") == "biggest"]
    verticals = [s for s in working if str(s.get("story_role") or "") == "vertical"]
    other = [s for s in working if str(s.get("story_role") or "") not in {"biggest", "vertical"}]

    biggest.sort(key=_editorial_impact_score, reverse=True)
    verticals.sort(key=_editorial_impact_score, reverse=True)
    other.sort(key=_editorial_impact_score, reverse=True)

    ordered = biggest[:3] + verticals[:2]
    seen = {_story_identity_key(x) for x in ordered}
    for item in biggest[3:] + verticals[2:] + other:
        key = _story_identity_key(item)
        if not key or key in seen:
            continue
        ordered.append(item)
        seen.add(key)

    return ordered[:5]


def _build_vertical_slate(curated: List[Dict[str, str]], n: int) -> List[Dict[str, str]]:
    by_vertical: Dict[str, List[Dict[str, str]]] = {v: [] for v in VERTICAL_ORDER}
    for item in curated:
        by_vertical.setdefault(_normalize_vertical_bucket(item.get("bucket", "")), []).append(item)

    for vertical in by_vertical:
        by_vertical[vertical].sort(key=_editorial_impact_score, reverse=True)

    selected: List[Dict[str, str]] = []
    used = set()

    def add_item(item: Dict[str, str]) -> None:
        key = _story_identity_key(item)
        if not key or key in used:
            return
        used.add(key)
        selected.append(item)

    if curated:
        add_item(max(curated, key=_editorial_impact_score))

    for vertical in VERTICAL_ORDER:
        for item in by_vertical.get(vertical, []):
            add_item(item)
            if len(selected) and _normalize_vertical_bucket(selected[-1].get("bucket", "")) == vertical:
                break

    if len(selected) < n:
        for item in sorted(curated, key=_editorial_impact_score, reverse=True):
            if len(selected) >= n:
                break
            add_item(item)

    return selected[:n]


def _compact_candidate_for_prompt(item: Dict[str, str]) -> str:
    bd = item.get("score_breakdown") or {}
    return (
        f"REF={_story_identity_key(item)} | TITLE={item.get('title','')} | PUBLISHER={item.get('publisher','')} | "
        f"PUBLISHED={item.get('published','')} | SCORE={item.get('growth_score', 0):.2f} | "
        f"AUTHORITY={bd.get('authority', 0)} | CONSEQUENCE={bd.get('forward_consequence', 0)} | "
        f"NUMERIC={bd.get('numeric_density', 0)} | CLIP={bd.get('clipability', 0)} | SUMMARY={item.get('summary','')}"
    )


def _match_ranked_candidate(ref_or_title: str, candidates: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    needle = (ref_or_title or "").strip().lower()
    if not needle:
        return None
    for c in candidates:
        if _story_identity_key(c) == needle:
            return c
    for c in candidates:
        if (c.get("link") or "").strip().lower() == needle:
            return c
    for c in candidates:
        title = re.sub(r"\s+", " ", (c.get("title") or "").strip().lower())
        if title == needle:
            return c
    for c in candidates:
        title = re.sub(r"\s+", " ", (c.get("title") or "").strip().lower())
        if needle in title or title in needle:
            return c
    return None


def _desk_rank_vertical(date_str: str, vertical: str, candidates: List[Dict[str, str]]) -> List[Dict[str, str]]:
    filtered = [x for x in candidates if _candidate_quality_pass(x)]
    ranked = sorted((filtered or candidates), key=_editorial_impact_score, reverse=True)
    if len(ranked) <= DESK_SHORTLIST_PER_VERTICAL:
        return [dict(x) for x in ranked]

    label = VERTICAL_LABELS.get(vertical, vertical)
    candidate_block = "\n".join([f"- {_compact_candidate_for_prompt(x)}" for x in ranked[:DESK_CONTEXT_PER_VERTICAL]])
    prompt = f"""
You are the Editor-in-Chief of The AI Edge on {date_str}.
You are selecting the strongest {label} stories for today's show.

Choose the top {DESK_SHORTLIST_PER_VERTICAL} candidates from the list below.
Selection priorities:
- strongest real-world consequence
- strongest authority / source credibility
- strongest operator or builder relevance
- strongest shareability / forwardable potential
- avoid weak rewrites and thin summaries

Return ONLY valid JSON:
{{
  "winner_ref": "REF value of the best candidate",
  "top_refs": ["REF1", "REF2", "REF3"],
  "editor_reason": "one sharp sentence on why the winner belongs",
  "share_angle": "one sentence someone would want to forward",
  "tomorrow_hook": "one sentence about what changes next"
}}

Candidates:
{candidate_block}
""".strip()
    try:
        raw = generate_text(prompt, temperature=0.15, max_tokens=700)
        j = _extract_json_object(raw) or {}
    except Exception:
        j = {}

    selected: List[Dict[str, str]] = []
    seen = set()
    for ref in (j.get("top_refs") or []):
        match = _match_ranked_candidate(str(ref), ranked)
        if not match:
            continue
        key = _story_identity_key(match)
        if key in seen:
            continue
        seen.add(key)
        selected.append(dict(match))
        if len(selected) >= DESK_SHORTLIST_PER_VERTICAL:
            break

    if not selected:
        selected = [dict(x) for x in ranked[:DESK_SHORTLIST_PER_VERTICAL]]

    winner_ref = str(j.get("winner_ref") or "").strip()
    if winner_ref:
        winner_match = _match_ranked_candidate(winner_ref, selected) or _match_ranked_candidate(winner_ref, ranked)
        if winner_match:
            key = _story_identity_key(winner_match)
            selected.sort(key=lambda x: 1 if _story_identity_key(x) == key else 0, reverse=True)

    if selected:
        selected[0]["editor_reason"] = (j.get("editor_reason") or "").strip()
        selected[0]["share_angle"] = (j.get("share_angle") or "").strip()
        selected[0]["tomorrow_hook"] = (j.get("tomorrow_hook") or "").strip()
    return selected


def _editor_in_chief_slate(date_str: str, curated: List[Dict[str, str]], n: int) -> List[Dict[str, str]]:
    by_vertical: Dict[str, List[Dict[str, str]]] = {v: [] for v in VERTICAL_ORDER}
    for item in curated:
        by_vertical.setdefault(_normalize_vertical_bucket(item.get("bucket", "")), []).append(item)
    for vertical in by_vertical:
        by_vertical[vertical].sort(key=_editorial_impact_score, reverse=True)

    desk_winners: List[Dict[str, str]] = []
    used = set()
    for vertical in VERTICAL_ORDER:
        ranked = _desk_rank_vertical(date_str, vertical, by_vertical.get(vertical, [])[:DESK_CONTEXT_PER_VERTICAL])
        if not ranked:
            continue
        winner = dict(ranked[0])
        winner["bucket"] = _normalize_vertical_bucket(winner.get("bucket", vertical))
        key = _story_identity_key(winner)
        if key and key not in used:
            desk_winners.append(winner)
            used.add(key)

    if len(desk_winners) < DESK_MIN_WINNERS:
        for item in _build_vertical_slate(curated, n=max(n, DESK_MIN_WINNERS)):
            key = _story_identity_key(item)
            if key in used:
                continue
            desk_winners.append(dict(item))
            used.add(key)
            if len(desk_winners) >= max(n, DESK_MIN_WINNERS):
                break

    if len(desk_winners) < n:
        for item in sorted(curated, key=_editorial_impact_score, reverse=True):
            key = _story_identity_key(item)
            if key in used:
                continue
            desk_winners.append(dict(item))
            used.add(key)
            if len(desk_winners) >= n:
                break

    return desk_winners[:max(n, DESK_MIN_WINNERS)]


def _load_previous_episode_context(today: str) -> Dict[str, object]:
    p = BASE_DIR / "episode_metadata.json"
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        if str(data.get("date") or "").strip() == str(today or "").strip():
            return {}
        return data
    except Exception:
        return {}


def _story_text_blob_for_repeat(item: Dict[str, str]) -> str:
    parts = [
        item.get("headline") or item.get("title") or "",
        item.get("why_shocking") or item.get("summary") or "",
        item.get("publisher") or "",
        item.get("source_url") or item.get("link") or "",
        " ".join([str(x) for x in (item.get("data_points") or [])[:4]]),
        " ".join([str(x) for x in (item.get("key_entities") or [])[:6]]),
    ]
    return " ".join([p for p in parts if p]).strip()


def _headline_family_key(text: str) -> str:
    s = (text or "").lower()
    s = re.sub(r"\|\s*(what it means next|what the numbers mean|why tomorrow gets harder).*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in re.sub(r"\s+", " ", s).strip().split() if t not in {"the", "a", "an", "with", "and", "for", "to", "in", "of", "on"}]
    return " ".join(tokens[:12])


def _story_entity_key(item: Dict[str, str]) -> str:
    low = _story_text_blob_for_repeat(item).lower()
    for canonical, aliases in ENTITY_ALIAS_GROUPS.items():
        if any(alias in low for alias in aliases):
            return canonical
    headline = (item.get("headline") or item.get("title") or "").strip()
    caps = [tok.lower() for tok in re.findall(r"\b[A-Z][A-Za-z0-9&.-]{2,}\b", headline)]
    for tok in caps:
        if tok not in {"today", "ai", "apps", "agents", "power", "news", "edge"}:
            return tok
    return ""


def _token_overlap_ratio(a: str, b: str) -> float:
    ta = set((a or "").split())
    tb = set((b or "").split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def _previous_story_titles(previous_meta: Dict[str, object]) -> List[str]:
    titles: List[str] = []
    title = str(previous_meta.get("title") or "").strip()
    if title:
        titles.append(title)
    stories = previous_meta.get("stories") if isinstance(previous_meta.get("stories"), list) else []
    for s in stories[:5]:
        if isinstance(s, dict):
            headline = str(s.get("headline") or s.get("title") or "").strip()
            if headline:
                titles.append(headline)
    return titles


def _repeat_penalty(item: Dict[str, str], previous_meta: Dict[str, object]) -> float:
    if not previous_meta:
        return 0.0
    penalty = 0.0
    item_link = (item.get("source_url") or item.get("link") or "").strip().lower()
    item_head = _headline_family_key(item.get("headline") or item.get("title") or "")
    item_entity = _story_entity_key(item)

    prev_titles = [_headline_family_key(x) for x in _previous_story_titles(previous_meta)]
    prev_stories = previous_meta.get("stories") if isinstance(previous_meta.get("stories"), list) else []
    prev_links = {str((s.get("source_url") or s.get("link") or "")).strip().lower() for s in prev_stories if isinstance(s, dict)}
    prev_entities = {_story_entity_key(s) for s in prev_stories if isinstance(s, dict)}

    if item_link and item_link in prev_links:
        penalty += 120.0
    if item_head and any(item_head == x for x in prev_titles if x):
        penalty += 120.0
    elif item_head and any(_token_overlap_ratio(item_head, x) >= 0.72 for x in prev_titles if x):
        penalty += 65.0
    if item_entity and item_entity in prev_entities:
        penalty += 32.0
    return penalty


def _selection_penalty(item: Dict[str, str], selected: List[Dict[str, str]]) -> float:
    if not selected:
        return 0.0
    penalty = 0.0
    entity = _story_entity_key(item)
    bucket = _normalize_vertical_bucket(item.get("bucket", ""))
    if entity:
        same_entity = sum(1 for s in selected if _story_entity_key(s) == entity)
        if same_entity >= 1:
            penalty += 24.0 * same_entity
    same_bucket = sum(1 for s in selected if _normalize_vertical_bucket(s.get("bucket", "")) == bucket)
    if same_bucket >= 2 and bucket != "topline":
        penalty += 18.0
    return penalty



def _rank_with_editorial_penalties(candidates: List[Dict[str, str]], previous_meta: Dict[str, object], selected: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, str]]:
    # v2.24: keep the old impact score, but add real AI heat, company fatigue,
    # routine-update demotion, and slate-diversity penalties before stories ever reach scripting.
    chosen = selected or []
    fatigue_counts = _company_fatigue_counts() if "_company_fatigue_counts" in globals() else {}
    return sorted(
        [dict(x) for x in candidates],
        key=lambda x: _competitive_story_score(x, previous_meta, selected=chosen, fatigue_counts=fatigue_counts) if "_competitive_story_score" in globals() else (_editorial_impact_score(x) - _repeat_penalty(x, previous_meta) - _selection_penalty(x, chosen)),
        reverse=True,
    )


def _can_add_story(item: Dict[str, str], selected: List[Dict[str, str]], role: str) -> bool:
    entity = _story_entity_key(item)
    bucket = _normalize_vertical_bucket(item.get("bucket", ""))
    bucket_counts = {}
    for s in selected:
        b = _normalize_vertical_bucket(s.get("bucket", ""))
        bucket_counts[b] = bucket_counts.get(b, 0) + 1

    if role == "biggest" and entity:
        if sum(1 for s in selected if str(s.get("story_role") or "") == "biggest" and _story_entity_key(s) == entity) >= 1:
            return False
    if entity:
        same_entity = sum(1 for s in selected if _story_entity_key(s) == entity)
        if role in {"biggest", "vertical"} and same_entity >= 2:
            return False
        if role == "flex" and same_entity >= 3:
            return False

    max_bucket = 2 if bucket in {"ai_agents", "ai_tools", "ai_code", "health_ai"} else 3
    if role in {"vertical", "flex"} and bucket_counts.get(bucket, 0) >= max_bucket:
        return False
    return True


def _story_non_date_number_count(item: Dict[str, str]) -> int:
    blob_parts = [item.get("headline") or item.get("title") or ""]
    blob_parts.extend([str(x) for x in (item.get("data_points") or [])[:6]])
    blob = " ".join(blob_parts)
    if not blob:
        return 0
    money_pct = re.findall(
        r"(?:\$|€|£)\s?\d[\d,.]*|\b\d+(?:\.\d+)?%\b|\b\d+(?:\.\d+)?\s*(?:million|billion|trillion|m|bn|b)\b",
        blob,
        flags=re.IGNORECASE,
    )
    quarters = re.findall(r"\bQ[1-4]\b", blob, flags=re.IGNORECASE)
    return len(money_pct) + len(quarters)


def _story_has_real_numbers(item: Dict[str, str]) -> bool:
    blob = " ".join([str(x) for x in (item.get("data_points") or [])[:6]])
    if "No explicit figures in snippet" in blob:
        return False
    return _story_non_date_number_count(item) >= 2


def _bucket_counts(stories: List[Dict[str, str]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for s in stories:
        b = _normalize_vertical_bucket(s.get("bucket", ""))
        counts[b] = counts.get(b, 0) + 1
    return counts


def _best_remaining_candidate(
    ranked_all: List[Dict[str, str]],
    used: set,
    selected: List[Dict[str, str]],
    previous_meta: Dict[str, object],
    required_bucket: Optional[str] = None,
) -> Optional[Dict[str, str]]:
    for item in _rank_with_editorial_penalties(ranked_all, previous_meta, selected=selected):
        key = _story_identity_key(item)
        if not key or key in used:
            continue
        bucket = _normalize_vertical_bucket(item.get("bucket", ""))
        if required_bucket and bucket != required_bucket:
            continue
        if not _can_add_story(item, selected, role="vertical" if required_bucket else "flex"):
            continue
        return dict(item)
    return None


def _rebalance_selected_stories(
    selected: List[Dict[str, str]],
    ranked_all: List[Dict[str, str]],
    previous_meta: Dict[str, object],
) -> List[Dict[str, str]]:
    if not selected:
        return selected

    selected = [dict(x) for x in selected]
    used = {_story_identity_key(x) for x in selected}
    counts = _bucket_counts(selected)

    def weakest_index_for_replacement(exclude_buckets: set[str]) -> Optional[int]:
        candidates = []
        for idx, item in enumerate(selected):
            bucket = _normalize_vertical_bucket(item.get("bucket", ""))
            if bucket in exclude_buckets:
                continue
            role = str(item.get("story_role") or "")
            score = _editorial_impact_score(item) - _repeat_penalty(item, previous_meta)
            role_penalty = 0 if role in {"biggest", "flex"} else 8
            bucket_penalty = 12 if counts.get(bucket, 0) > 1 else 0
            candidates.append((score + role_penalty - bucket_penalty, idx))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][1]

    for over_bucket in ["ai_agents", "ai_tools"]:
        while counts.get(over_bucket, 0) > 2:
            replacement_bucket = next((b for b in ["ai_code", "health_ai", "topline"] if counts.get(b, 0) == 0), None)
            if not replacement_bucket:
                break
            candidate = _best_remaining_candidate(ranked_all, used, selected, previous_meta, required_bucket=replacement_bucket)
            if not candidate:
                break
            idx = weakest_index_for_replacement(exclude_buckets={replacement_bucket})
            if idx is None:
                break
            old_key = _story_identity_key(selected[idx])
            used.discard(old_key)
            candidate["story_role"] = selected[idx].get("story_role") or candidate.get("story_role") or "vertical"
            selected[idx] = candidate
            used.add(_story_identity_key(candidate))
            counts = _bucket_counts(selected)

    for wanted_bucket in ["ai_code", "health_ai"]:
        if counts.get(wanted_bucket, 0) > 0:
            continue
        candidate = _best_remaining_candidate(ranked_all, used, selected, previous_meta, required_bucket=wanted_bucket)
        if not candidate:
            continue
        idx = weakest_index_for_replacement(exclude_buckets={wanted_bucket, "health_ai"})
        if idx is None:
            continue
        replace_score = _editorial_impact_score(selected[idx]) - _repeat_penalty(selected[idx], previous_meta)
        candidate_score = _editorial_impact_score(candidate) - _repeat_penalty(candidate, previous_meta)
        if candidate_score + 18 < replace_score:
            continue
        old_key = _story_identity_key(selected[idx])
        used.discard(old_key)
        candidate["story_role"] = selected[idx].get("story_role") or candidate.get("story_role") or "vertical"
        selected[idx] = candidate
        used.add(_story_identity_key(candidate))
        counts = _bucket_counts(selected)

    if len(counts) < 3:
        missing_candidates = [b for b in ["topline", "ai_tools", "ai_agents", "ai_code", "health_ai"] if counts.get(b, 0) == 0]
        for wanted_bucket in missing_candidates:
            candidate = _best_remaining_candidate(ranked_all, used, selected, previous_meta, required_bucket=wanted_bucket)
            if not candidate:
                continue
            idx = weakest_index_for_replacement(exclude_buckets={wanted_bucket})
            if idx is None:
                continue
            replace_score = _editorial_impact_score(selected[idx]) - _repeat_penalty(selected[idx], previous_meta)
            candidate_score = _editorial_impact_score(candidate) - _repeat_penalty(candidate, previous_meta)
            if candidate_score + 14 < replace_score:
                continue
            old_key = _story_identity_key(selected[idx])
            used.discard(old_key)
            candidate["story_role"] = selected[idx].get("story_role") or candidate.get("story_role") or "vertical"
            selected[idx] = candidate
            used.add(_story_identity_key(candidate))
            counts = _bucket_counts(selected)
            if len(counts) >= 3:
                break

    counts = _bucket_counts(selected)
    for bucket, count in list(counts.items()):
        if count <= 2:
            continue
        alternatives = [b for b in ["ai_code", "health_ai", "ai_tools", "ai_agents", "topline"] if counts.get(b, 0) == 0]
        if not alternatives:
            continue
        replacement_bucket = alternatives[0]
        candidate = _best_remaining_candidate(ranked_all, used, selected, previous_meta, required_bucket=replacement_bucket)
        if not candidate:
            continue
        weakest_same_bucket = None
        weakest_score = float("inf")
        for idx, item in enumerate(selected):
            if _normalize_vertical_bucket(item.get("bucket", "")) != bucket:
                continue
            score = _editorial_impact_score(item) - _repeat_penalty(item, previous_meta)
            if score < weakest_score:
                weakest_score = score
                weakest_same_bucket = idx
        if weakest_same_bucket is None:
            continue
        candidate_score = _editorial_impact_score(candidate) - _repeat_penalty(candidate, previous_meta)
        if candidate_score + 20 < weakest_score:
            continue
        old_key = _story_identity_key(selected[weakest_same_bucket])
        used.discard(old_key)
        candidate["story_role"] = selected[weakest_same_bucket].get("story_role") or candidate.get("story_role") or "vertical"
        selected[weakest_same_bucket] = candidate
        used.add(_story_identity_key(candidate))
        counts = _bucket_counts(selected)

    return selected


def pick_top_stories(intel_items: List[Dict[str, str]], n: int = 5, date_str: Optional[str] = None) -> List[Dict[str, str]]:
    if not intel_items:
        return []

    date_str = date_str or datetime.date.today().isoformat()
    previous_meta = _load_previous_episode_context(date_str)
    memory = load_show_memory()
    curated = select_story_candidates(intel_items, n=max(n * 12, 80), memory=memory, bucket_cap=STORY_BUCKET_CAP)
    if not curated:
        ranked = sorted(intel_items, key=_combined_story_score, reverse=True)
        curated = ranked[:max(n * 10, 60)]

    ranked_all = _rank_with_editorial_penalties(curated, previous_meta, selected=[])

    selected: List[Dict[str, str]] = []
    used = set()
    biggest_count = 0
    biggest_buckets_seen: set[str] = set()
    biggest_entities_seen: set[str] = set()

    for item in ranked_all:
        key = _story_identity_key(item)
        if not key or key in used:
            continue
        bucket = _normalize_vertical_bucket(item.get("bucket", ""))
        entity = _story_entity_key(item)
        if bucket in biggest_buckets_seen and biggest_count < 2:
            continue
        if entity and entity in biggest_entities_seen:
            continue
        if not _can_add_story(item, selected, role="biggest"):
            continue
        item["story_role"] = "biggest"
        selected.append(item)
        used.add(key)
        biggest_buckets_seen.add(bucket)
        if entity:
            biggest_entities_seen.add(entity)
        biggest_count += 1
        if biggest_count >= 3:
            break

    if biggest_count < 3:
        for item in _rank_with_editorial_penalties(ranked_all, previous_meta, selected=selected):
            key = _story_identity_key(item)
            if not key or key in used:
                continue
            if not _can_add_story(item, selected, role="biggest"):
                continue
            item["story_role"] = "biggest"
            selected.append(item)
            used.add(key)
            biggest_count += 1
            if biggest_count >= 3:
                break

    covered_buckets = {_normalize_vertical_bucket(x.get("bucket", "")) for x in selected}
    preferred_verticals = [b for b in ["health_ai", "ai_code", "ai_tools", "ai_agents"] if b not in covered_buckets]
    preferred_verticals += [b for b in ["health_ai", "ai_code", "ai_tools", "ai_agents"] if b not in preferred_verticals]

    vertical_count = 0
    for bucket in preferred_verticals:
        candidate = _best_remaining_candidate(ranked_all, used, selected, previous_meta, required_bucket=bucket)
        if not candidate:
            continue
        score = _editorial_impact_score(candidate) - _repeat_penalty(candidate, previous_meta)
        if score < 24.0:
            continue
        candidate["story_role"] = "vertical"
        selected.append(candidate)
        used.add(_story_identity_key(candidate))
        vertical_count += 1
        if vertical_count >= 2:
            break

    for item in _rank_with_editorial_penalties(ranked_all, previous_meta, selected=selected):
        if len(selected) >= max(n, 5):
            break
        key = _story_identity_key(item)
        if not key or key in used:
            continue
        if not _can_add_story(item, selected, role="flex"):
            continue
        item["story_role"] = item.get("story_role") or "flex"
        selected.append(item)
        used.add(key)

    if len(selected) < max(n, 5):
        for item in ranked_all:
            if len(selected) >= max(n, 5):
                break
            key = _story_identity_key(item)
            if not key or key in used:
                continue
            item["story_role"] = item.get("story_role") or "flex"
            selected.append(item)
            used.add(key)

    selected = _rebalance_selected_stories(selected[:max(n, 5)], ranked_all, previous_meta)

    stories = [_candidate_to_story(x) for x in selected[:max(n, 5)]]
    stories = _dedupe_story_list(stories)
    enriched = enrich_stories_with_data(stories[:max(n, 5)])
    enriched = attach_story_scores(enriched, curated)

    raw_by_key = {_story_identity_key(x): x for x in selected}
    for s in enriched:
        raw = raw_by_key.get(_story_identity_key(s))
        if raw:
            if raw.get("tomorrow_hook") and not s.get("tomorrow_hook"):
                s["tomorrow_hook"] = raw.get("tomorrow_hook", "")
            if raw.get("share_angle"):
                s["share_angle"] = raw.get("share_angle", "")
            if raw.get("editor_reason"):
                s["editor_reason"] = raw.get("editor_reason", "")
            if raw.get("story_role"):
                s["story_role"] = raw.get("story_role")

    ordered = order_stories_for_episode(_dedupe_story_list(enriched)[:max(n, 5)])
    ordered = _enforce_lead_story_gate(ordered[:max(n, 5)], ranked_all, previous_meta, date_str)
    ordered = _dedupe_story_families([_coerce_story_record(dict(s)) for s in ordered])
    # Final safety fill: never publish blank duplicate slots.
    for cand in _apply_competitive_editorial_order(ranked_all, previous_meta, selected=ordered):
        if len(ordered) >= max(n, 5):
            break
        trial = _dedupe_story_families(ordered + [_coerce_story_record(dict(cand))])
        if len(trial) > len(ordered):
            ordered = trial
    return ordered[:max(n, 5)]


# ----------------------------
# SCRIPTING (structured 5 segments)
# ----------------------------
# SCRIPTING (structured 5 segments)
# ----------------------------
def _word_count(s: str) -> int:

    return len(re.findall(r"\b\w+\b", s or ""))


def estimate_minutes_from_text(script: str) -> float:
    return _word_count(script) / max(1.0, WORDS_PER_MINUTE)

def _max_consecutive_speaker_lines(text: str) -> int:
    best = 0
    current = 0
    last = None
    for raw in (text or "").splitlines():
        m = SPEAKER_RE.match(raw.strip())
        if not m:
            continue
        spk = m.group(1).upper()
        if spk == last:
            current += 1
        else:
            current = 1
            last = spk
        best = max(best, current)
    return best


def _speaker_line_counts(text: str) -> Dict[str, int]:
    counts: Dict[str, int] = {"ALEX": 0, "JAMIE": 0, "RUFUS": 0}
    for raw in (text or "").splitlines():
        m = SPEAKER_RE.match(raw.strip())
        if not m:
            continue
        counts[m.group(1).upper()] = counts.get(m.group(1).upper(), 0) + 1
    return counts


def _cue_count(text: str, pattern: re.Pattern) -> int:
    return len(pattern.findall(text or ""))


def _long_spoken_line_count(text: str, max_words: int) -> int:
    count = 0
    for raw in (text or "").splitlines():
        m = SPEAKER_RE.match(raw.strip())
        if not m:
            continue
        words = len(re.findall(r"\b\w+\b", m.group(2)))
        if words > max_words:
            count += 1
    return count


def _script_targets() -> Tuple[int, int, int]:
    min_words = int(MIN_MINUTES * WORDS_PER_MINUTE * 1.02)
    target_words = int(TARGET_MINUTES * WORDS_PER_MINUTE * 1.00)
    max_words = int(MAX_MINUTES * WORDS_PER_MINUTE * 1.10)
    return min_words, target_words, max_words


def _segment_word_targets() -> List[int]:
    min_words, target_words, max_words = _script_targets()

    # Segment weights tuned for the 5-part show structure:
    # cold open/topline, Jamie human desk, Rufus desk, builder/operator block, close
    weights = [0.13, 0.24, 0.18, 0.29, 0.16]

    # For the Eleven-backed show, pauses, transitions, beds, and more natural pacing
    # add meaningful runtime. We therefore target a tighter script than the legacy build.
    backend = os.getenv("AUDIO_BACKEND", "openai").strip().lower()
    compression = 0.88 if backend == "eleven" else 0.96

    effective_target = max(min_words, int(target_words * compression))
    effective_target = min(effective_target, max_words)

    seg = [max(320, int(effective_target * w)) for w in weights]

    # Put any remainder into Segment 4, the most flexible desk.
    remainder = effective_target - sum(seg)
    seg[3] += remainder

    # Absolute ceilings by segment to stop the old long-form drift.
    hard_caps = [620, 980, 760, 1120, 620]
    seg = [min(seg[i], hard_caps[i]) for i in range(5)]

    # Rebalance after caps while respecting hard caps.
    deficit = effective_target - sum(seg)
    flex_order = [3, 1, 2, 4, 0]
    for idx in flex_order:
        if deficit <= 0:
            break
        room = hard_caps[idx] - seg[idx]
        if room <= 0:
            continue
        add = min(room, deficit)
        seg[idx] += add
        deficit -= add

    return seg


def _segment_header(i: int) -> str:
    return f"### SEGMENT {i}"



def _story_block(stories: List[Dict[str, str]]) -> str:
    out = []
    for i, s in enumerate(_dedupe_story_families(stories[:5])):
        dp = s.get("data_points") if isinstance(s.get("data_points"), list) else []
        dp_txt = "; ".join([str(x).strip() for x in dp if str(x).strip()][:6])
        if not dp_txt:
            dp_txt = "No hard data points found in the snippet; do not invent numbers."
        pub = (s.get("publisher") or "").strip()
        pdate = (s.get("published") or "").strip()
        why = (s.get("why_shocking") or s.get("summary") or "").strip()
        url = (s.get("source_url") or s.get("link") or "").strip()
        tomorrow = (s.get("tomorrow_hook") or "").strip()
        receipt_score = _receipt_quality_score(s)
        out.append(
            f"{i+1}. {_story_display_headline(s)}\n"
            f"   Publisher: {pub}\n"
            f"   Published: {pdate}\n"
            f"   Receipt quality: {receipt_score}/10\n"
            f"   Why it matters: {why}\n"
            f"   Data points: {dp_txt}\n"
            f"   Tomorrow hook: {tomorrow}\n"
            f"   Source: {url}"
        )
    return "\n".join(out).strip()


def _strict_dialogue_rules() -> str:
    return (
        'HARD FORMAT RULES (non-negotiable):\n'
        '- Output MUST be dialogue lines only using EXACT labels: "ALEX:", "JAMIE:", "RUFUS:"\n'
        '- Every spoken line MUST start with one of those labels. No unlabeled narration.\n'
        '- Segment markers are allowed as lines starting with "###" and will NOT be spoken.\n'
        '- "[MUSIC]" may appear as a standalone line.\n'
        '- Do not add any other headings, bullets, or markdown.\n'
        '- This is not a headline relay. It is a shaped three-person show with curiosity, reveal, argument, comic release, and a practical takeaway.\n'
        '- Think Kenny-and-Jillian style chemistry: one host drives curiosity, the co-host reacts honestly, and the facts become a little story people want to hear again. Do NOT copy them; use the lesson of warmth, timing, playful learning, and repeatable show rituals.\n'
        '- The listener must leave smarter. Every segment should teach one reusable idea, mental model, or mistake to avoid.\n'
        '- Each segment needs a mini-arc: curiosity question, simple explanation, playful pushback, receipt, consequence, and a small payoff.\n'
        '- Use humor like seasoning: quick, human, a little dry, never goofy for too long. The joke must reveal character, clarify the story, or make the lesson memorable.\n'
        '- Use plain-English teaching phrases naturally: the simple version, think of it like, the part people miss, the operator lesson, the mistake teams make.\n'
        '- Default spoken lines should usually be 6-34 words and 1-2 sentences, but let strong exchanges breathe when someone is building a case.\n'
        '- Avoid dead monologues, but do NOT rotate turns so fast that nobody can build a point. A sharp exchange can run 4-7 turns before Alex steps back in.\n'
        '- Alex must actively run the room, but he should interrupt with purpose rather than constant maintenance chatter.\n'
        '- Jamie must sound extremely intelligent, polished, emotionally readable, and grounded. She should occasionally tease Alex or Rufus when the moment calls for it.\n'
        '- Rufus must stay dry, British, surgical, and compact, with at least one dry quip or saying where it fits.\n'
        '- Every segment must include at least one interruption or control cue, at least two audible realism cues, one receipt/data point or explicit admission that the snippet is thin, and one genuinely clipable line.\n'
        '- Use bracketed realism cues sparingly and tastefully: [laughs], [sharp exhale], [scoffs], [dry laugh], [under his breath], [audible disbelief].\n'
        '- Across the segment, vary emotional temperature. Do not let three consecutive exchanges sit at the same emotional level.\n'
    )


def _segment_assignment(seg_num: int) -> str:
    if seg_num == 1:
        return (
            "ACT 1 — The Hook, Promise, and Lesson. Open mid-argument with a surprising claim, a little comic friction, and one clean listener question. Then [MUSIC]. "
            "Immediately after [MUSIC], Alex lands a warm, premium The Ledger sponsor hit, welcomes the audience, and frames the episode spine: what today's stories teach us about power, risk, and who has to react tomorrow. "
            "Do not recite the five stories like a shopping list. Give the audience a reason to care, a simple concept they will understand by the end, and a reason to stay."
        )
    if seg_num == 2:
        return (
            "ACT 2 — The Human/Operator Angle. Alex, Jamie and Rufus may all participate. This is the approachable, smart, slightly playful explanation scene. "
            "Jamie should make the abstract story feel real: budgets, jobs, patients, developers, teams, compliance, or the person who gets blamed. "
            "Build one Kenny-and-Jillian-style learning beat: Alex asks the obvious question, Jamie explains it in plain English, Alex jokes or pushes back, Jamie corrects him with warmth and edge, and the listener learns a reusable AI concept."
        )
    if seg_num == 3:
        return (
            "ACT 3 — Receipts and Skepticism. Alex throws to Rufus, who must separate evidence from theater. "
            "Rufus should say when receipts are thin, land the money/incentives read, and give one dry British undercut that makes the point memorable. "
            "Jamie challenges him once so this does not become a lecture; Alex turns their disagreement into the takeaway."
        )
    if seg_num == 4:
        return (
            "ACT 4 — The Table Fight. All three are in. This is the episode's best chemistry scene: playful disagreement, callback, receipt, practical consequence. "
            "Give Jamie and Rufus a real sparring window. Let Alex enjoy it for a beat before he reins it in. "
            "One moment should feel funny enough to clip, but the joke must reveal the stakes."
        )
    return (
        "ACT 5 — The Readout and Tomorrow Hook. Tie the stories into one lesson, not five summaries. "
        "The final movement must include The Ledger Readout energy: what changed, who wins, who is exposed, what serious operators do tomorrow, and the one mental model the audience should keep. "
        "End with a human, unresolved question that makes tomorrow's episode feel necessary."
    )

def _sanitize_segment_speakers(seg_text: str, allowed: Optional[set] = None) -> str:

    if not seg_text:
        return ""
    allowed_set = {a.upper() for a in (allowed or set())}
    out: List[str] = []
    for raw in seg_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("###") or line.upper() == "[MUSIC]":
            out.append("[MUSIC]" if line.upper() == "[MUSIC]" else line)
            continue
        m = SPEAKER_RE.match(line)
        if not m:
            continue
        spk = m.group(1).upper()
        txt = m.group(2).strip()
        if allowed_set and spk not in allowed_set:
            continue
        if txt:
            out.append(f"{spk}: {txt}")
    return "\n".join(out).strip()




def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())).strip()

META_PROMPT_LEAK_PATTERNS = [
    r"\bnever bubbly\b",
    r"\bnever valley[ -]?girl\b",
    r"\bprofessionally irritated(?: when needed)?\b",
    r"\bexecutive-bright\b",
    r"\barticulate,? executive-bright\b",
    r"\bbartlett-style color voice\b",
    r"\bflirty,? bubbly,? or valley-girl\b",
]


def _strip_meta_prompt_leak(text: str) -> str:
    s = text or ""
    for pat in META_PROMPT_LEAK_PATTERNS:
        s = re.sub(pat, "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" ,;-[]")
    return s


def _stale_future_lines(script: str, date_str: str) -> List[str]:
    current_year = int((date_str or datetime.date.today().isoformat())[:4])
    bad: List[str] = []
    seen = set()
    for raw in (script or "").splitlines():
        m = SPEAKER_RE.match(raw.strip())
        if not m:
            continue
        spoken = m.group(2).strip()
        for hit in STALE_FUTURE_YEAR_RE.finditer(spoken):
            try:
                yr = int(hit.group(1))
            except Exception:
                continue
            if yr < current_year:
                line = raw.strip()
                if line not in seen:
                    seen.add(line)
                    bad.append(line)
                break
    return bad


def enforce_temporal_consistency(script: str, date_str: str) -> str:
    stale_lines = _stale_future_lines(script, date_str)
    if not stale_lines:
        return script

    prompt = f"""
You are repairing stale time references in a podcast script.
Episode date: {date_str}.

RULES:
- A future prediction cannot point to a past year relative to the episode date.
- Preserve the speaker label exactly.
- Keep the line sharp, current, and natural.
- Do not add narration, bullets, or markdown.
- Return ONLY valid JSON with this shape:
{{
  "replacements": [
    {{"from": "ORIGINAL FULL LINE", "to": "REVISED FULL LINE"}}
  ]
}}

Lines to fix:
""" + "\n".join(stale_lines)

    try:
        raw = generate_text(prompt, temperature=0.15, max_tokens=900)
        payload = _extract_json_object(raw) or {}
        reps = payload.get("replacements") if isinstance(payload.get("replacements"), list) else []
        mapping = {}
        for item in reps:
            if not isinstance(item, dict):
                continue
            src = str(item.get("from", "")).strip()
            dst = str(item.get("to", "")).strip()
            if src and dst and SPEAKER_RE.match(dst):
                mapping[src] = dst
        if mapping:
            out_lines = []
            for raw_line in (script or "").splitlines():
                out_lines.append(mapping.get(raw_line.strip(), raw_line))
            script = "\n".join(out_lines)
    except Exception as e:
        _safe_print(f"    ⚠️ Temporal consistency repair skipped: {e}")

    # Fallback: make obviously stale future verbs less wrong even if model repair fails.
    current_year = int((date_str or datetime.date.today().isoformat())[:4])
    out_lines = []
    for raw in (script or "").splitlines():
        line = raw
        m = SPEAKER_RE.match(raw.strip())
        if m:
            spoken = m.group(2)
            if any(int(y) < current_year for y in re.findall(r"\b(20\d{2})\b", spoken)) and STALE_FUTURE_YEAR_RE.search(spoken):
                fixed = spoken
                fixed = re.sub(r"\bwill occur\b", "played out", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bwill happen\b", "happened", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bwill be\b", "was", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bis expected to\b", "was expected to", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bare expected to\b", "were expected to", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bmay see\b", "may have seen", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bmight see\b", "might have seen", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bcan see\b", "could see", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bby\s+(20\d{2})\b", "by then", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bthrough\s+(20\d{2})\b", "through that period", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\binto\s+(20\d{2})\b", "into that period", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bexpected to\b", "expected to", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bset to\b", "set to", fixed, flags=re.IGNORECASE)
                fixed = re.sub(r"\bgoing to\b", "going to", fixed, flags=re.IGNORECASE)
                line = f"{m.group(1).upper()}: {fixed.strip()}"
        out_lines.append(line)
    return "\n".join(out_lines)


def _fallback_theledgr_read(sponsor: Dict[str, str]) -> str:
    tagline = (sponsor.get("tagline") or "Decision-grade AI signal that helps you make better calls at work.").strip()
    cta = (sponsor.get("cta") or f"Subscribe at {THELEDGR_SPOKEN_URL}.").strip()
    return (
        "ALEX: This show is brought to you by The Ledger — "
        f"{tagline} "
        f"{cta}"
    ).strip()


def ensure_sponsor_delivery(script: str, sponsors: List[Dict[str, str]]) -> str:
    if not any(_is_theledgr_sponsor(s) for s in sponsors or []):
        return script
    low = (script or "").lower()
    has_name = bool(THELEDGR_NAME_RE.search(low))
    has_url = bool(THELEDGR_URL_RE.search(low))
    if has_name and has_url:
        return script

    sponsor = next((s for s in (sponsors or []) if _is_theledgr_sponsor(s)), {"name": "TheLEDGR", "tagline": "", "cta": ""})
    fallback = _fallback_theledgr_read(sponsor)
    lines = (script or "").splitlines()
    inserted = False
    out: List[str] = []
    for idx, line in enumerate(lines):
        out.append(line)
        if not inserted and line.strip().upper() == "[MUSIC]":
            out.append(fallback)
            inserted = True
    if not inserted:
        out.insert(1 if out else 0, fallback)
    return "\n".join(out).strip()


def _sponsor_validation_issues(script: str, sponsors: List[Dict[str, str]]) -> List[str]:
    issues: List[str] = []
    if any(_is_theledgr_sponsor(s) for s in sponsors or []):
        low = (script or "").lower()
        if not THELEDGR_NAME_RE.search(low):
            issues.append("TheLEDGR sponsor name is missing from the episode script.")
        if not THELEDGR_URL_RE.search(low):
            issues.append("TheLEDGR spoken URL is missing from the episode script.")
    return issues

def _story_anchor_terms(stories: Optional[List[Dict[str, str]]]) -> set[str]:
    anchors: set[str] = set()
    for story in stories or []:
        for blob in [
            story.get("headline") or "",
            story.get("why_shocking") or "",
            " ".join([str(x) for x in (story.get("data_points") or [])[:4]]),
            " ".join([str(x) for x in (story.get("key_entities") or [])[:6]]),
            story.get("share_angle") or "",
            story.get("editor_reason") or "",
        ]:
            for tok in re.findall(r"[A-Za-z0-9€$%][A-Za-z0-9€$%\-_]{2,}", blob):
                low = tok.lower().strip(".,:;!?")
                if len(low) >= 4:
                    anchors.add(low)
    return anchors

def _forwardable_line_score(text: str) -> int:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return 0
    low = cleaned.lower()
    score = 0
    if 55 <= len(cleaned) <= 175:
        score += 1
    if re.search(r"(?:\$|€|£)\s?\d|\d+%|\b\d{4}\b|\b\d+[mkb]?\b", cleaned, flags=re.IGNORECASE):
        score += 3
    if any(h in low for h in FORWARDABLE_HINTS):
        score += 1
    if any(h in low for h in FORWARDABLE_CONSEQUENCE_HINTS):
        score += 3
    if any(h in low for h in FORWARDABLE_SHOCK_HINTS):
        score += 2
    if any(p in low for p in [
        "this means", "what happens", "the real", "the problem", "the risk", "the edge",
        "the question is", "the truth is", "the blunt truth", "here's the catch",
        "that means", "which means", "what that tells you"
    ]):
        score += 2
    if re.search(r"\b(not .* but|more than|less than|instead of|so you're telling me|the real risk|the real question)\b", low):
        score += 1
    if cleaned.endswith("?"):
        score += 1
    return score

def is_forwardable_line_text(text: str) -> bool:
    low = (text or "").lower()
    has_number = bool(re.search(r"(?:\$|€|£)\s?\d|\d+%|\b\d{4}\b|\b\d+[mkb]?\b", text or "", flags=re.IGNORECASE))
    has_consequence = any(h in low for h in FORWARDABLE_CONSEQUENCE_HINTS)
    has_shock = any(h in low for h in FORWARDABLE_SHOCK_HINTS)
    return _forwardable_line_score(text) >= 6 and (has_number or has_consequence or has_shock)


def extract_forwardable_moments(script: str, stories: Optional[List[Dict[str, str]]] = None, max_items: int = 4) -> List[Dict[str, str]]:
    anchors = _story_anchor_terms(stories)
    candidates: List[Dict[str, object]] = []
    seen: set[str] = set()

    weak_openers = (
        "first up",
        "so,",
        "so ",
        "exactly, alex",
        "exactly alex",
        "let's start",
        "we start",
        "the article",
        "published on",
        "the event is",
        "it sounds like",
        "absolutely",
        "and while",
        "meanwhile",
        "that’s a significant risk",
        "that's a significant risk",
        "speaking of",
    )

    for raw in script.splitlines():
        line = raw.strip()
        m = SPEAKER_RE.match(line)
        if not m:
            continue
        speaker = m.group(1).upper()
        spoken = m.group(2).strip()
        key = normalize_text(spoken)
        if not spoken or key in seen:
            continue
        seen.add(key)

        low = spoken.lower()
        score = _forwardable_line_score(spoken)
        if score < 5:
            continue
        if any(low.startswith(prefix) for prefix in weak_openers):
            score -= 3
        if "published on" in low or "article from" in low or "according to" in low:
            score -= 6
        if re.search(r"\b(and while|meanwhile|speaking of|another big development|huge leap forward|revolutionizing healthcare)\b", low):
            score -= 5

        has_number = bool(re.search(r"(?:\$|€|£)\s?\d|\d+%|\b\d{4}\b|\b\d+[mkb]?\b", spoken, flags=re.IGNORECASE))
        has_consequence = any(h in low for h in FORWARDABLE_CONSEQUENCE_HINTS)
        has_shock = any(h in low for h in FORWARDABLE_SHOCK_HINTS)
        has_contrast = bool(re.search(r"\b(?:but|except|instead|the catch|the problem|the real risk|the real question|what matters is)\b", low))

        # Summary transitions are not forwardable. A forwardable line must contain a take, tension, consequence, or joke.
        has_take_shape = bool(re.search(r"\b(real question|real story|who gets blamed|who owns|power shift|permission layer|liability|exposed|tomorrow|not .* but|the catch|the problem|splendid|lovely|bleakest|root access|no adult supervision)\b", low))
        if not has_take_shape and not (has_number and (has_consequence or has_shock or has_contrast)):
            score -= 4
        if len(spoken) > 220:
            score -= 3

        tokens = {tok.lower().strip(".,:;!?") for tok in re.findall(r"[A-Za-z0-9€$%][A-Za-z0-9€$%\-_]{2,}", spoken)}
        anchor_hits = len(tokens & anchors) if anchors else 0
        story_hits = 0
        for story in stories or []:
            title_tokens = {tok.lower() for tok in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-_]{2,}", story.get("headline") or "")}
            if tokens & title_tokens:
                story_hits += 1

        score += min(anchor_hits, 2)
        score += min(story_hits, 2)
        if has_contrast:
            score += 1
        if speaker == "RUFUS" and ("[" in spoken or "come on" in low or has_contrast):
            score += 1

        if score < 6:
            continue

        candidates.append({
            "speaker": speaker,
            "text": spoken,
            "score": score,
            "anchor_hits": anchor_hits,
            "story_hits": story_hits,
            "has_number": has_number,
            "has_consequence": has_consequence,
            "has_shock": has_shock,
            "has_contrast": has_contrast,
        })

    candidates.sort(
        key=lambda x: (
            1 if (x["has_number"] or x["has_consequence"] or x["has_shock"] or x["has_contrast"]) else 0,
            x["anchor_hits"],
            x["story_hits"],
            x["score"],
            len(x["text"]),
        ),
        reverse=True,
    )

    out: List[Dict[str, object]] = []
    used_speakers: set[str] = set()
    used_norms: set[str] = set()
    for c in candidates:
        if len(out) >= max_items:
            break
        norm = normalize_text(str(c["text"]))
        if norm in used_norms:
            continue
        if len(out) < 2 and int(c["anchor_hits"]) == 0:
            continue
        if len(out) < 2 and int(c["score"]) < 8:
            continue
        if len(out) < 3 and c["speaker"] in used_speakers and len({str(x["speaker"]) for x in candidates}) > 1:
            continue
        out.append({"speaker": c["speaker"], "text": c["text"], "score": c["score"]})
        used_speakers.add(str(c["speaker"]))
        used_norms.add(norm)

    if len(out) < max_items:
        for c in candidates:
            if len(out) >= max_items:
                break
            norm = normalize_text(str(c["text"]))
            if norm in used_norms:
                continue
            out.append({"speaker": c["speaker"], "text": c["text"], "score": c["score"]})
            used_norms.add(norm)

    return out[:max_items]


def _is_theledgr_sponsor(sponsor: Dict[str, str]) -> bool:

    return (sponsor.get("name") or "").strip().lower() == "theledgr"


def _sponsor_prompt_lines(sponsor: Dict[str, str]) -> str:
    name = (sponsor.get("name") or "Sponsor").strip()
    tagline = (sponsor.get("tagline") or "").strip()
    cta = (sponsor.get("cta") or "").strip()
    if _is_theledgr_sponsor(sponsor):
        return (
            f"Sponsor: {name}\n"
            f"Tagline: {tagline}\n"
            f"CTA: {cta}\n"
            "- Keep the read improvisational, native, and interesting. It should feel like the hosts are riffing, not switching into ad voice.\n"
            "- Alex should ad-lib the setup or analogy, but he must still land the value proposition and the CTA cleanly.\n"
            "- Keep it to 2-4 tight sentences.\n"
            "- Make the sponsor feel useful, loved, and premium, not salesy. It should sound like something the hosts genuinely value and are happy to plug because it helps the audience.\n"
            f"- Alex must say the brand as 'The Ledger' and the URL exactly as {THELEDGR_SPOKEN_URL}.\n"
        )
    return (
        f"Sponsor: {name}\n"
        f"Tagline: {tagline}\n"
        f"CTA: {cta}\n"
        "- This is a paid sponsor. Keep it improvisational and native to the conversation, but still hit the sponsor name, core value, and CTA clearly once.\n"
        "- Do not invent claims beyond the provided sponsor fields.\n"
        "- Keep it to 2-4 tight sentences and make it sound premium and interesting, not stiff.\n"
    )







def _episode_learning_concept(stories: List[Dict[str, str]]) -> str:
    blob = " ".join([_story_display_headline(s) + " " + (s.get("why_shocking") or "") for s in stories[:5]]).lower()
    if any(k in blob for k in ["mcp", "security", "vulnerability", "code execution", "breach", "attack"]):
        return "agent surface area"
    if any(k in blob for k in ["permission", "workflow", "agent", "copilot", "assistant"]):
        return "permission layer"
    if any(k in blob for k in ["health", "clinical", "patient", "medicine", "hospital"]):
        return "clinical risk transfer"
    if any(k in blob for k in ["bank", "finance", "aml", "fraud", "compliance"]):
        return "liability chain"
    if any(k in blob for k in ["chip", "gpu", "compute", "datacenter", "inference"]):
        return "compute bottleneck"
    if any(k in blob for k in ["model", "benchmark", "openai", "anthropic", "deepmind", "gemini"]):
        return "model moat"
    return "leverage shift"


def build_episode_learning_promise(stories: List[Dict[str, str]]) -> Dict[str, object]:
    concept = _episode_learning_concept(stories)
    spine = _episode_spine(stories) if "_episode_spine" in globals() else "AI is moving from headline noise to operator consequence."
    glossary = {
        "permission layer": "who can approve, access, trigger, delete, escalate, or spend when an AI agent starts acting",
        "agent surface area": "every tool, server, connector, and permission an agent can touch becomes a new place for risk",
        "clinical risk transfer": "the moment AI moves from advice to care workflow, responsibility shifts onto doctors, hospitals, vendors, and patients",
        "liability chain": "the trail of accountability when an automated decision causes financial, legal, or operational damage",
        "compute bottleneck": "the constraint created when demand for intelligence outruns chips, power, data centers, or inference economics",
        "model moat": "the advantage a lab builds when its model, data, distribution, and ecosystem make it hard to replace",
        "leverage shift": "the hidden power change underneath a headline: who gains control, who loses options, and who has to react",
    }
    mental_model = glossary.get(concept, glossary["leverage shift"])
    promise = {
        "concept": concept,
        "plain_english": mental_model,
        "listener_promise": f"By the end of this episode, the listener should understand {concept}: {mental_model}.",
        "operator_lesson": "Do not ask only what launched. Ask who gains control, who inherits risk, and what decision changes tomorrow.",
        "episode_spine": spine,
        "teaching_moves_required": [
            "Alex asks the obvious listener question",
            "Jamie explains the concept in plain English",
            "Rufus gives a receipt, money trail, or dry undercut",
            "The hosts turn the concept into an operator lesson",
        ],
    }
    try:
        LEARNING_PROMISE_PATH.write_text(json.dumps(promise, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return promise


def _learning_promise_prompt(stories: List[Dict[str, str]]) -> str:
    promise = build_episode_learning_promise(stories)
    return (
        "EPISODE LEARNING PROMISE:\n"
        f"- Concept the audience must learn: {promise['concept']}\n"
        f"- Plain English version: {promise['plain_english']}\n"
        f"- Listener promise: {promise['listener_promise']}\n"
        f"- Operator lesson: {promise['operator_lesson']}\n"
        "- Teach it through banter, not a lecture. Alex asks the obvious question, Jamie translates, Rufus adds the receipt or dry undercut.\n"
        "- At least once, use a memorable analogy that makes the concept stick.\n"
    )


def _script_has_learning_arc(script: str, stories: List[Dict[str, str]]) -> bool:
    low = (script or "").lower()
    concept = _episode_learning_concept(stories).lower()
    teaching_phrases = [
        "simple version", "plain english", "think of it like", "part people miss", "operator lesson",
        "mental model", "what that means", "the mistake", "so wait", "explain", "means",
    ]
    return concept in low and sum(1 for p in teaching_phrases if p in low) >= 2


def _append_teaching_arc_fallback_if_needed(script: str, stories: List[Dict[str, str]], date_str: str) -> str:
    if _script_has_learning_arc(script, stories):
        return script
    promise = build_episode_learning_promise(stories)
    addon = [
        "ALEX: Wait — before we wrap this, give me the simple version. What did we actually learn today?",
        f"JAMIE: The useful mental model is {promise['concept']}. In plain English, it means {promise['plain_english']}.",
        "RUFUS: [dry laugh] Which is a marvellous way of saying the shiny bit gets the applause and the boring control layer gets the money.",
        f"ALEX: So the operator lesson is: {promise['operator_lesson']}",
        "JAMIE: Exactly. That is the reason this matters tomorrow, not just today.",
    ]
    marker = re.search(r"^###\s*SEGMENT\s*5\b", script, flags=re.IGNORECASE | re.MULTILINE)
    if not marker:
        return (script.rstrip() + "\n" + "\n".join(addon)).strip()
    # Insert near the beginning of Segment 5, after the marker and first spoken setup if possible.
    lines = script.splitlines()
    seg5_idx = next((i for i, ln in enumerate(lines) if re.match(r"^###\s*SEGMENT\s*5\b", ln.strip(), flags=re.IGNORECASE)), None)
    if seg5_idx is None:
        return (script.rstrip() + "\n" + "\n".join(addon)).strip()
    insert_at = min(len(lines), seg5_idx + 2)
    lines[insert_at:insert_at] = addon
    return "\n".join(lines).strip()

def build_forwardable_targets(stories: List[Dict[str, str]]) -> List[Dict[str, str]]:
    top = stories[0] if stories else {}
    h1 = _headline_title_core(top) if "_headline_title_core" in globals() else (_story_display_headline(top) or "today's AI shift")
    entity = _story_entity_key(top) or "the biggest AI player"
    targets = [
        {"type": "alex_pressure_question", "speaker": "ALEX", "target": f"Wait — if {entity} wins the permission layer, who owns the decision when the AI acts?"},
        {"type": "jamie_human_consequence", "speaker": "JAMIE", "target": "The uncomfortable part is this does not stay in a demo. It lands on budgets, patients, developers, and somebody's name on the approval chain."},
        {"type": "rufus_dry_undercut", "speaker": "RUFUS", "target": "Splendid. We have automated the work and preserved the blame. Very efficient, in the bleakest possible sense."},
        {"type": "power_shift", "speaker": "ALEX", "target": f"The story is not the announcement. The story is the power shift underneath {h1}."},
        {"type": "tomorrow_tension", "speaker": "JAMIE", "target": "Tomorrow morning, the serious question is not who launched something. It is who has to change the plan because of it."},
        {"type": "comic_learning_beat", "speaker": "RUFUS", "target": "That is not a workflow. That is a tiny intern with root access and no adult supervision."},
    ]
    return targets

def _forwardable_targets_prompt(stories: List[Dict[str, str]]) -> str:
    targets = build_forwardable_targets(stories)
    try:
        FORWARDABLE_TARGETS_PATH.write_text(json.dumps(targets, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    lines = ["MANDATORY FORWARDABLE MOMENTS TO NATURALLY WEAVE INTO THE EPISODE:"]
    for t in targets:
        lines.append(f"- {t['speaker']} / {t['type']}: {t['target']}")
    lines.append("These should sound natural, not copy-pasted. Use the meaning even if you rephrase.")
    return "\n".join(lines)


def _find_insert_after_music(lines: List[str]) -> int:
    for idx, line in enumerate(lines):
        if line.strip().upper() == "[MUSIC]":
            return idx + 1
    return 1 if lines else 0



def _build_theledgr_readout_lines(stories: List[Dict[str, str]], date_str: str) -> List[str]:
    top = stories[0] if stories else {}
    title = _headline_title_core(top) if "_headline_title_core" in globals() else (_story_display_headline(top) or "today's AI move")
    win_entity = _story_entity_key(top) or "whoever controls the next AI workflow"
    return [
        "ALEX: The Ledger Readout — this is the part The Ledger exists for. Headlines tell you what launched. The Ledger tells you what it changes.",
        f"JAMIE: What changed: {title}. Who wins: the operators who see the second-order consequence before budget, workflow, or risk decisions harden.",
        f"RUFUS: Who is exposed? Anyone treating this like a press release instead of a leverage shift. Very brave, in the way standing under a piano is brave.",
        f"ALEX: What serious operators do tomorrow: read The Ledger, pressure-test the roadmap, and ask where the liability lands. Subscribe at {THELEDGR_SPOKEN_URL}.",
    ]

def ensure_theledgr_readout(script: str, stories: List[Dict[str, str]], date_str: str) -> str:
    low = (script or "").lower()
    has_readout = "theledgr readout" in low or "the ledger readout" in low
    has_url = bool(THELEDGR_URL_RE.search(low))
    if has_readout and has_url:
        return script
    lines = (script or "").splitlines()
    insert_at = _find_insert_after_music(lines)
    readout_lines = _build_theledgr_readout_lines(stories, date_str)
    # Avoid duplicating the plain fallback sponsor if it was already inserted right after [MUSIC].
    lines[insert_at:insert_at] = readout_lines
    return "\n".join(lines).strip()


def _append_forwardable_fallbacks_if_needed(script: str, stories: List[Dict[str, str]]) -> str:
    moments = extract_forwardable_moments(script, stories=stories, max_items=FORWARDABLE_MIN_PER_EPISODE)
    if len(moments) >= FORWARDABLE_MIN_PER_EPISODE:
        return script
    targets = build_forwardable_targets(stories)
    addon = ["### SEGMENT 4"]
    for t in targets[: max(1, FORWARDABLE_MIN_PER_EPISODE - len(moments))]:
        addon.append(f"{t['speaker']}: {t['target']}")
    m = re.search(r"^###\s*SEGMENT\s*5\b", script, flags=re.IGNORECASE | re.MULTILINE)
    block = "\n".join(addon[1:]).strip()
    if m and block:
        return (script[:m.start()].rstrip() + "\n" + block + "\n\n" + script[m.start():].lstrip()).strip()
    return (script.rstrip() + "\n" + block).strip()


def build_forwardable_exchange_map(script: str, stories: List[Dict[str, str]]) -> Dict[str, object]:
    targets = build_forwardable_targets(stories)
    lines = [ln.strip() for ln in (script or "").splitlines() if SPEAKER_RE.match(ln.strip())]
    mapped = []
    for t in targets:
        speaker = t["speaker"]
        target_norm = normalize_text(t["target"])
        best = ""
        best_score = 0.0
        target_tokens = set(target_norm.split())
        for ln in lines:
            m = SPEAKER_RE.match(ln)
            if not m or m.group(1).upper() != speaker:
                continue
            spoken = m.group(2).strip()
            tokens = set(normalize_text(spoken).split())
            overlap = len(tokens & target_tokens) / max(1, len(target_tokens))
            score = overlap + (_forwardable_line_score(spoken) / 20.0)
            if score > best_score:
                best_score = score
                best = spoken
        mapped.append({
            "type": t["type"],
            "speaker": speaker,
            "target": t["target"],
            "matched_line": best,
            "match_score": round(best_score, 2),
            "forwardable": bool(best and _forwardable_line_score(best) >= 5),
        })
    return {"targets": targets, "matches": mapped, "minimum_required": FORWARDABLE_MIN_PER_EPISODE}


def build_sponsor_delivery_report(script: str, stories: List[Dict[str, str]], date_str: str) -> Dict[str, object]:
    low = (script or "").lower()
    has_name = bool(THELEDGR_NAME_RE.search(low))
    has_url = bool(THELEDGR_URL_RE.search(low))
    has_readout = "theledgr readout" in low or "the ledger readout" in low
    main_read_present = bool(re.search(
        r"^ALEX:\s*Today[’']s episode is brought to you by The Ledger\b",
        script or "",
        flags=re.IGNORECASE | re.MULTILINE,
    ))
    end_tag_match = re.search(
        r"^(JAMIE|RUFUS):\s*A quick final note: today[’']s episode was brought to you by The Ledger\b",
        script or "",
        flags=re.IGNORECASE | re.MULTILINE,
    )
    answers = {
        "what_changed": "what changed" in low or any((_headline_title_core(s) if "_headline_title_core" in globals() else s.get("headline", "")).lower()[:20] in low for s in stories[:1]),
        "who_wins": "who wins" in low or "wins" in low,
        "who_is_exposed": "exposed" in low,
        "operator_tomorrow": "tomorrow" in low and ("operator" in low or "roadmap" in low or "budget" in low),
    }
    score = 0
    score += 2 if has_name else 0
    score += 2 if has_url else 0
    score += 3 if has_readout else 0
    score += sum(1 for v in answers.values() if v)
    return {
        "date": date_str,
        "TheLEDGR_Readout_present": has_readout,
        "brand_present": has_name,
        "spoken_url_present": has_url,
        "cta_present": bool(re.search(r"\b(subscribe|read|go to|visit)\b", low)),
        "main_read_present": main_read_present,
        "main_read_speaker": "ALEX" if main_read_present else None,
        "rotating_end_tag_present": bool(end_tag_match),
        "rotating_end_tag_speaker": end_tag_match.group(1).upper() if end_tag_match else None,
        "sponsor_bed_expected": False,
        "sponsor_audio_style": "dry_voice_with_separate_boundary_pauses",
        "readout_answers": answers,
        "sponsor_tone_score": min(10, score),
        "strongest_story": stories[0].get("headline") if stories else "",
    }



def build_episode_aircheck(script: str, stories: List[Dict[str, str]], pack: Dict[str, str], sponsors: List[Dict[str, str]], date_str: str) -> Dict[str, object]:
    title = pack.get("yt_title") or ""
    desc = pack.get("show_notes_hook") or pack.get("yt_description") or ""
    moments = extract_forwardable_moments(script, stories=stories, max_items=6)
    sponsor = build_sponsor_delivery_report(script, stories, date_str)
    clean_stories = _dedupe_story_families([_coerce_story_record(dict(s)) for s in stories if _story_display_headline(s)])
    buckets = {_normalize_vertical_bucket(s.get("bucket", "")) for s in clean_stories}
    lead_heat = _ai_heat_score(clean_stories[0]) if clean_stories else 0.0
    receipt_scores = [_receipt_quality_score(s) for s in clean_stories[:5]]
    duplicate_family_risk = len(clean_stories) < len([s for s in stories if _story_display_headline(s)])
    blank_story_slot = len(clean_stories) < min(5, len(stories)) or any(not _story_display_headline(s) for s in stories[:5])
    targets = build_forwardable_exchange_map(script, clean_stories)
    target_hits = sum(1 for m in targets.get("matches", []) if m.get("forwardable"))
    checks = {
        "lead_story_heat": lead_heat >= 46.0,
        "lead_receipts": bool(receipt_scores and receipt_scores[0] >= 3),
        "story_variety": len(buckets) >= 3,
        "no_duplicate_story_family": not duplicate_family_risk,
        "no_blank_story_slots": not blank_story_slot,
        "title_quality": bool(title and not BAD_TITLE_FRAGMENT_RE.search(title) and len(title) >= 28),
        "description_quality": bool(desc and not BAD_MARKETING_OPENERS_RE.search(desc) and not BAD_TITLE_FRAGMENT_RE.search(desc) and len(desc) >= 90),
        "sponsor_quality": sponsor.get("TheLEDGR_Readout_present") and sponsor.get("spoken_url_present") and sponsor.get("brand_present"),
        "forwardable_moments": len(moments) >= FORWARDABLE_MIN_PER_EPISODE and target_hits >= 3,
        "learning_arc": _script_has_learning_arc(script, clean_stories),
        "cast_chemistry": all(name in script for name in ["ALEX:", "JAMIE:", "RUFUS:"]) and ("[" in script or "come on" in script.lower() or "lovely" in script.lower() or "splendid" in script.lower()),
        "malformed_metadata": not (BAD_TITLE_FRAGMENT_RE.search(title or "") or BAD_MARKETING_OPENERS_RE.search(desc or "")),
    }
    score = round(100.0 * sum(1 for v in checks.values() if v) / max(1, len(checks)), 1)
    # Hard caps: a show with weak heat, thin receipts, duplicate families, or blank story slots cannot grade itself as excellent.
    caps = []
    if not checks["lead_story_heat"]:
        caps.append(74.0)
    if not checks["lead_receipts"]:
        caps.append(72.0)
    if not checks["no_duplicate_story_family"]:
        caps.append(68.0)
    if not checks["no_blank_story_slots"]:
        caps.append(64.0)
    if min(receipt_scores or [0]) < 2:
        caps.append(76.0)
    if not checks.get("learning_arc"):
        caps.append(75.0)
    if caps:
        score = round(min(score, min(caps)), 1)
    return {
        "date": date_str,
        "score": score,
        "pass": score >= 75.0,
        "checks": checks,
        "lead_heat": lead_heat,
        "receipt_scores": receipt_scores,
        "duplicate_family_risk": duplicate_family_risk,
        "blank_story_slot": blank_story_slot,
        "forwardable_count": len(moments),
        "forwardable_target_hits": target_hits,
        "sponsor": sponsor,
        "learning_promise": build_episode_learning_promise(clean_stories),
        "title": title,
        "description_first_180": (desc or "")[:180],
        "note": "Strict v2.26 teaching-arc aircheck. Lead heat, receipts, blank slots, duplicate story families, and missing learning arc cap the score before TTS/audio.",
    }

def _episode_spine(stories: List[Dict[str, str]]) -> str:
    if not stories:
        return "Today's AI story is moving from headline noise to operator consequence."
    blob = " ".join([_story_display_headline(s) + " " + (s.get("why_shocking") or "") for s in stories[:5]]).lower()
    if "security" in blob or "vulnerability" in blob or "code execution" in blob:
        return "AI is moving from helpful assistant to active attack surface; the question is who controls it and who gets blamed."
    if "health" in blob or "clinical" in blob or "patient" in blob:
        return "AI is moving into higher-stakes human systems; the question is whether governance can catch up before liability does."
    if "agent" in blob or "workflow" in blob or "copilot" in blob:
        return "AI agents are moving from demos to permission layers; the real fight is control, liability, and leverage."
    if "chip" in blob or "gpu" in blob or "compute" in blob:
        return "The model race is becoming an infrastructure race; intelligence now depends on who can afford the next answer."
    return "The headline is not the product launch; the real story is who gained leverage and who has to react tomorrow."


def _segment_prompt(seg_num: int, seg_words_min: int, seg_words_target: int, date_str: str,
                    stories: List[Dict[str, str]], sponsors: List[Dict[str, str]]) -> str:
    sponsor_1 = sponsors[0] if len(sponsors) > 0 else {"name": "Sponsor", "tagline": "", "cta": ""}
    sponsor_2 = sponsors[1] if len(sponsors) > 1 else {"name": "Sponsor", "tagline": "", "cta": ""}
    sponsor_3 = sponsors[2] if len(sponsors) > 2 else {"name": "Sponsor", "tagline": "", "cta": ""}

    extra = ""
    if seg_num in (1, 2, 3, 4):
        extra += (
            "- DO NOT sign off.\n"
            "- DO NOT say goodbye, thanks for listening, until tomorrow, or anything that sounds like the end of the show.\n"
            "- Keep the energy open and forward-moving. This is not the close.\n"
            "- CRITICAL: avoid dead monologues, but do NOT rotate turns so fast that nobody can build a case. Let Jamie and Rufus occasionally hold 2-4 connected turns when sharpening an argument.\n"
            "- Follow an interesting answer with a substantive response. Reactions and interruptions are optional; give complete thoughts room to land.\n"
            "- Keep dialogue alive, conflict-aware, and writer-room sharp, but allow arguments to breathe before Alex cuts back in.\n"
            "- Alex should feel stronger by speaking less often and landing harder when he does step in.\n"
            "- Every segment needs one line that sounds like a text message someone would forward.\n"
        )

    if seg_num == 1:
        extra += (
            "Start mid-argument (hook). Then a standalone line: [MUSIC]. "
            "Immediately after [MUSIC], Alex must deliver a short, premium TheLEDGR sponsor line before the welcome and lineup.\n"
            "- The sponsor should feel useful, sharp, loved, and native to the show, not like a generic ad break. The hosts should sound like they enjoy giving this plug because it pays the bills and helps the audience.\n"
            f"- Alex must say the brand as 'The Ledger' and the URL exactly as {THELEDGR_SPOKEN_URL}.\n"
            "- The sponsor must make listeners feel that TheLEDGR helps them make better daily decisions, cut through noise, and stay ahead at work.\n"
            "- In the cold open and lineup, say at least 3 explicit numbers, dates, dollar amounts, or benchmark figures out loud naturally.\n"
            "- Alex should ask the listener-question everybody is already thinking.\n"
            "- Alex must sound like a Joe Rogan-style instigator: curious, amused, slightly dangerous, and pushing the room forward without sounding rushed.\n"
            "- Give the actual development a clear consequence. No required interruption, laugh, or invented tomorrow tension.\n"
            "- Alex must welcome the audience and set up the rest of the episode, not close it.\n"
        )
    elif seg_num == 2:
        extra += (
            "Alex, Jamie and Rufus may all participate; let Rufus challenge Jamie's human-impact argument when relevant.\n"
            "- Alex must open the segment with a clear setup or turn, then give Jamie room to make the case.\n"
            "- Jamie must not sound like a presenter. She must react to Alex in real time, cut in naturally, and help create banter.\n"
            "- Let Jamie challenge or reframe a specific claim when useful. Give Alex room to answer; do not count interruptions.\n"
            "- Jamie should sound emotionally alive: amused, incredulous, impressed, concerned, or lightly offended when the line calls for it.\n"
            "- Give Alex and Jamie enough room to actually shape the story before the next interruption. Jamie should sound grounded, highly credible, and formidable next to Alex.\n"
            "- Jamie must land at least one line that feels personal, dangerous, absurd, or darkly funny.\n"
        )
    elif seg_num == 3:
        extra += (
            "Alex must throw to Rufus in the first spoken exchange, then Rufus takes over.\n"
            "Rufus defaults to a substantive global-desk exchange. Use an imagined sourced location only when it explains the mechanism; never claim real presence.\n"
            "He must connect the money, the politics, and the geopolitical consequence.\n"
            "Give Alex and Rufus enough runway to build the argument before the next interruption.\n"
            "Include at least one dry British quip or undercut that only Rufus would say, and one memorable British turn of phrase.\n"
            "If a sponsor beat appears in this segment, Rufus should lead it and make it feel premium, sly, and genuinely approving rather than dutiful.\n"
            "Jamie must challenge Rufus at least once before the segment ends, and their exchange should include one sarcastic jab or dry undercut before Alex regains control.\n"
            "This segment should hand momentum forward, not sound like the end of the episode.\n"
            f"Sponsor: {sponsor_1['name']}\n"
            f"Tagline: {sponsor_1.get('tagline','')}\n"
            f"CTA: {sponsor_1.get('cta','')}\n"
        )
    elif seg_num == 4:
        extra += (
            "Alex must tee up the turn. Include ONE woven-in host-read sponsor naturally if it fits the conversation, and make it feel warm, premium, and happily plugged rather than obligated.\n"
            f"Sponsor: {sponsor_2['name']}\n"
            f"Tagline: {sponsor_2.get('tagline','')}\n"
            f"CTA: {sponsor_2.get('cta','')}\n"
            "- Jamie should lead the sponsor beat in this segment if it appears, and it should feel intelligent, native, and genuinely enthusiastic.\n"
            "- Include one callback to something said earlier in the episode.\n"
            "- Jamie must actively play off both Alex and Rufus. She should challenge Rufus if he becomes too cold or purely strategic.\n"
            "- Jamie and Rufus must have one genuine sparring exchange with wit, sarcasm, and a little amusement before Alex cuts through it.\n"
            "- Include one moment where Jamie reacts with genuine offense, disbelief, or frustration at the human cost of the story.\n"
            "- Include one quick interjection and one listener-facing 'pick a side' question.\n"
            "- This segment must contain one line strong enough that a listener would forward it.\n"
        )
    elif seg_num == 5:
        extra += (
            "Alex must open the closing segment and land the practical takeaway.\n"
            "Jamie should leave the audience with the human implication and must sound emotionally invested, not polished.\n"
            "She should respond directly to Rufus if he lands a cynical or detached prediction.\n"
            "Rufus should leave one sharp, slightly cynical prediction.\n"
            "Before the close, Jamie and Rufus should have one final teasing disagreement or sharp exchange that shows their chemistry.\n"
            "End with a final micro sponsor tag or aside only if it feels native and genuinely warm toward the sponsor.\n"
            "The final 2-3 lines must make tomorrow feel necessary.\n"
            "- End on an unresolved edge, not a tidy summary.\n"
            f"Sponsor: {sponsor_3['name']}\n"
            f"Tagline: {sponsor_3.get('tagline','')}\n"
            f"CTA: {sponsor_3.get('cta','')}\n"
        )

    story_block = _story_block(stories)
    assignment = _segment_assignment(seg_num)
    receipts_warning = _hard_receipt_instruction(stories)
    forwardable_targets = _forwardable_targets_prompt(stories)
    episode_spine = _episode_spine(stories)
    learning_promise = _learning_promise_prompt(stories)

    return f"""
You are writing a DAILY podcast episode called "The AI Edge" for {date_str}.
This is ONLY {_segment_header(seg_num)} of the episode.

PERSONAS:
- ALEX (Host): Joe Rogan-style host energy. Swagger, curiosity, challenge, amused dominance, and real room control. He asks the listener-question everybody is already thinking, calls out weak framing, cuts through waffle, and gets a handle on the room when Jamie and Rufus start running. He does not interject on every beat; when the exchange is getting good, he lets it breathe for a few turns before cutting back in.
- JAMIE (Co-host): extremely intelligent, polished, emotionally alive, and fast. She makes AI feel human, reacts like a real person, and can sound sharp, incredulous, or frustrated when the story deserves it. She should sound grounded, credible, and formidable.
- RUFUS (Analyst): British dry wit, finance/policy/regulatory edge, always tracking the money, incentives, and geopolitical consequence. He keeps his unique British sayings, is the receipts machine, and often lands the funniest or most devastating line in the room.

{_strict_dialogue_rules()}

SEGMENT REQUIREMENTS:
- The FIRST line MUST be exactly: "{_segment_header(seg_num)}"
- Suggested segment length is {seg_words_min} words (target ~{seg_words_target} words).
- Avoid filler openers like “let’s dive in”.
- Use many labeled turns with variation in length. This should feel interrupted and alive, but key arguments must have enough room to land before Alex cuts back in.
- Segment 1 must give Jamie and Rufus real air, not just cameo lines.
- Segment 3 gives Rufus a substantive money-and-power exchange with his friends. Scenery and laughter are optional.
- Segments 4 and 5 must keep all three hosts active.
- Every segment should contain at least one line that sounds memorable enough to share.

DATA REQUIREMENTS (non-negotiable):
- For every story you discuss in THIS segment, you MUST speak at least 2 explicit data points
  (numbers/dates/amounts) from the provided "Data points" lines in TODAY'S STORIES.
- Mention the publisher at least once when introducing a story.
- Do NOT invent numbers. If a story has "No explicit figures in snippet", say that plainly.
- If a story is thin on hard numbers, pivot to consequence, incentives, regulation, customers, developers, patients, or market impact.

EPISODE SPINE:
{episode_spine}

{learning_promise}

WHAT THIS SEGMENT MUST DO:
{assignment}

RECEIPTS STANDARD:
{receipts_warning}

FORWARDABLE / HUMOR TARGETS:
{forwardable_targets}

SPECIAL INSTRUCTIONS FOR THIS SEGMENT:
{extra}

{_forwardable_targets_prompt(stories)}

TODAY'S STORIES:
{story_block}

NOW OUTPUT ONLY THIS SEGMENT.
""".strip()


def _segment_validate(seg_text: str, seg_num: int, seg_words_min: int, seg_words_max: int) -> List[str]:

    issues: List[str] = []
    if not seg_text.strip().startswith(_segment_header(seg_num)):
        issues.append(f"Segment {seg_num} missing required first line '{_segment_header(seg_num)}'.")

    for ln in seg_text.splitlines():
        line = ln.strip()
        if not line:
            continue
        if line.startswith("###") or line.upper() == "[MUSIC]":
            continue
        if not SPEAKER_RE.match(line):
            issues.append("Found non-labeled spoken line(s).")
            break

    wc = _word_count(seg_text)
    # Word-count bands are advisory, never validation failures.

    if seg_num == 1:
        lines = [l.strip() for l in seg_text.splitlines() if l.strip()]
        try:
            music_idx = next(i for i, l in enumerate(lines) if l.upper() == "[MUSIC]")
        except StopIteration:
            issues.append("Segment 1 missing required [MUSIC] marker.")
            music_idx = None

        if music_idx is not None:
            pre_music_dialogue = [l for l in lines[1:music_idx] if SPEAKER_RE.match(l)]
            if len(pre_music_dialogue) < MIN_COLD_OPEN_LINES:
                issues.append(
                    f"Cold open too short before [MUSIC] ({len(pre_music_dialogue)} lines). Minimum is {MIN_COLD_OPEN_LINES}."
                )

    if _digit_count(seg_text) < MIN_DIGITS_PER_SEGMENT:
        issues.append(
            f"Low numeric density in segment (digits={_digit_count(seg_text)}). Minimum is {MIN_DIGITS_PER_SEGMENT}."
        )
    if seg_num < 5 and EARLY_SIGNOFF_RE.search(seg_text or ""):
        issues.append(f"Segment {seg_num} contains premature sign-off language.")

    if seg_num < 5:
        spoken_lines = [l.strip() for l in seg_text.splitlines() if SPEAKER_RE.match(l.strip())]
        tail_lines = spoken_lines[-4:]
        if any(SOFT_SEGMENT_END_RE.search(re.sub(r"^(ALEX|JAMIE|RUFUS)\s*:\s*", "", x, flags=re.IGNORECASE)) for x in tail_lines):
            issues.append(f"Segment {seg_num} ends like a mini-wrap instead of pushing forward.")

    if _max_consecutive_speaker_lines(seg_text) > MAX_CONSECUTIVE_SAME_SPEAKER_LINES:
        issues.append("Too much monologue or sequential turn-taking. Break up consecutive same-speaker lines.")


    counts = _speaker_line_counts(seg_text)
    if counts.get("ALEX", 0) < 4:
        issues.append("Alex is not active enough in this segment. He must drive the room.")
    if seg_num == 1 and min(counts.get("JAMIE", 0), counts.get("RUFUS", 0)) < 2:
        issues.append("Segment 1 needs real contributions from both Jamie and Rufus, not cameo lines.")
    if seg_num == 2 and min(counts.get("ALEX", 0), counts.get("JAMIE", 0)) < 6:
        issues.append("Segment 2 needs more active back-and-forth from both Alex and Jamie.")
    if seg_num == 3 and counts.get("RUFUS", 0) < 7:
        issues.append("Segment 3 needs more Rufus lines so his on-location scene and dry wit actually land.")
    if seg_num == 3 and counts.get("ALEX", 0) < 4:
        issues.append("Segment 3 still needs Alex actively steering Rufus, not disappearing.")
    if seg_num in (4, 5) and min(counts.get("ALEX", 0), counts.get("JAMIE", 0), counts.get("RUFUS", 0)) < 4:
        issues.append("All three hosts need to stay actively in the scene in this segment.")

    if _cue_count(seg_text, INTERRUPTION_CUE_RE) < MIN_INTERRUPTION_CUES_PER_SEGMENT:
        issues.append("Not enough interruption or control cues. The scene feels too polite.")

    reaction_target = MIN_REACTION_CUES_PER_SEGMENT if seg_num < 5 else max(1, MIN_REACTION_CUES_PER_SEGMENT - 1)
    if _cue_count(seg_text, REACTION_CUE_RE) < reaction_target:
        issues.append("Not enough audible realism cues. Add sparse laughs, scoffs, huffs, or disbelief beats.")

    if _cue_count(seg_text, ALEX_CONTROL_CUE_RE) < MIN_ALEX_CONTROL_CUES_PER_SEGMENT:
        issues.append("Alex does not seize control clearly enough in this segment.")

    if seg_num == 3 and re.search(r"\b(?:from|here in|out here in|on the ground in|joining us from)\b", seg_text, flags=re.IGNORECASE) is None:
        issues.append("Segment 3 is missing Rufus's on-location frame.")
    return issues


def _segment_repair_prompt(seg_num: int, seg_words_min: int, seg_words_target: int,
                           issues: List[str], seg_text: str) -> str:
    seg_specific = ""
    if seg_num == 2:
        seg_specific = (
            "- SEGMENT 2 allows ALEX, JAMIE and RUFUS to exchange views.\n"
            "- Delete ANY RUFUS lines and do NOT reintroduce RUFUS.\n"
        )

    signoff_fix = ""
    if any("premature sign-off" in (x or "").lower() for x in issues):
        signoff_fix = (
            "- Remove all goodbye, wrap-up, end-of-show, or tomorrow-style language.\n"
            "- Keep the segment open and forward-moving.\n"
        )

    excerpt = _json_safe_text(seg_text, max_chars=5000)

    return f"""
You are repairing ONLY {_segment_header(seg_num)} for "The AI Edge".

CURRENT ISSUES:
{chr(10).join([f"- {x}" for x in issues])}

NON-NEGOTIABLE:
- First line MUST be exactly "{_segment_header(seg_num)}"
- Output MUST be dialogue lines only with EXACT labels: ALEX:, JAMIE:, RUFUS:
- Every spoken line MUST start with one of those labels.
{seg_specific}{signoff_fix}- Keep lines SHORT, punchy, and spoken.
- Avoid monologues. Force more turns, interruptions, reactions, and contrast.
- Suggested segment length is {seg_words_min} words and should target about {seg_words_target}.

SEGMENT EXCERPT TO REPAIR:
{excerpt}
""".strip()

def _sanitize_dialogue_only(text: str, allowed_speakers: Optional[set] = None) -> str:
    if not text:
        return ""
    out: List[str] = []
    last_speaker: Optional[str] = None

    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue

        if line.startswith("###"):
            out.append(line)
            last_speaker = None
            continue

        if line.upper() == "[MUSIC]":
            out.append("[MUSIC]")
            last_speaker = None
            continue

        m = SPEAKER_RE.match(line)
        if m:
            spk = m.group(1).upper()
            txt = m.group(2).strip()
            if allowed_speakers is not None and spk not in allowed_speakers:
                last_speaker = None
                continue
            if txt:
                out.append(f"{spk}: {txt}")
                last_speaker = spk
            else:
                last_speaker = None
            continue

        if last_speaker:
            if allowed_speakers is not None and last_speaker not in allowed_speakers:
                continue
            out.append(f"{last_speaker}: {line}")

    return "\n".join(out).strip()


def _generate_segment(seg_num: int, seg_words_min: int, seg_words_target: int, date_str: str,
                      stories: List[Dict[str, str]], sponsors: List[Dict[str, str]]) -> str:
    seg_words_max = max(seg_words_min + 120, int(seg_words_target * 1.10))
    prompt = _segment_prompt(seg_num, seg_words_min, seg_words_target, date_str, stories, sponsors)
    seg_text = ""

    for attempt in range(1, SEGMENT_ATTEMPTS + 1):
        seg_text = generate_text(prompt, temperature=0.72, max_tokens=2200)

        if seg_num == 2:
            seg_text = _sanitize_segment_speakers(seg_text, allowed={"ALEX", "JAMIE"})
            if not seg_text.strip().startswith(_segment_header(seg_num)):
                seg_text = f"{_segment_header(seg_num)}\n{seg_text}".strip()

        wc = _word_count(seg_text)
        issues = _segment_validate(seg_text, seg_num, seg_words_min, seg_words_max)
        _safe_print(
            f"    ✍️ Segment {seg_num} attempt {attempt}/{SEGMENT_ATTEMPTS} "
            f"(min {seg_words_min}, max {seg_words_max}): {wc} words"
        )

        if not issues:
            return seg_text.strip()

        prompt = _segment_repair_prompt(seg_num, seg_words_min, seg_words_target, issues, seg_text)

    return seg_text.strip()


def _trim_script_to_max_words(script: str, max_words: int) -> str:
    # Preserve complete dialogue; length alone never removes content.
    return script


def _pad_script_to_min_words(script: str, min_words: int, stories: List[Dict[str, str]], date_str: str) -> str:
    # Do not manufacture filler to reach a planning target.
    return script


def validate_script(script: str, stories: Optional[List[Dict[str, str]]] = None) -> List[str]:
    issues: List[str] = []
    for i in range(1, 6):
        if not re.search(rf"^###\s*SEGMENT\s*{i}\b", script, flags=re.IGNORECASE | re.MULTILINE):
            issues.append(f"Missing segment marker: ### SEGMENT {i}")

    for ln in script.splitlines():
        line = ln.strip()
        if not line:
            continue
        if line.startswith("###") or line.upper() == "[MUSIC]":
            continue
        if not SPEAKER_RE.match(line):
            issues.append("Found non-labeled spoken line(s).")
            break

    min_words, _, max_words = _script_targets()
    wc = _word_count(script)
    # Word-count bands are advisory, never validation failures.

    if re.search(r"```|<html|<body|^Title:|^Podcast:", script, flags=re.IGNORECASE | re.MULTILINE):
        issues.append("Contains non-dialogue formatting blocks.")

    # Editorial heuristics must not veto a structurally valid daily episode.
    # The writer's shareable_exchange.json assesses the approved multi-host clip;
    # this older detector counts individual lines and is advisory only.
    try:
        moment_count = len(extract_forwardable_moments(
            script, stories=stories, max_items=FORWARDABLE_MIN_PER_EPISODE
        ))
        if moment_count < FORWARDABLE_MIN_PER_EPISODE:
            _safe_print(f"Advisory: legacy detector found {moment_count} forwardable lines; continuing production. See shareable_exchange.json.")
    except Exception as exc:
        _safe_print(f"Advisory: legacy forwardable-line detector unavailable ({type(exc).__name__}); continuing production.")
    return issues


def enforce_episode_numeric_density(script: str, stories: List[Dict[str, str]], date_str: str) -> str:
    if _digit_count(script) >= MIN_DIGITS_PER_EPISODE:
        return script

    deficit = MIN_DIGITS_PER_EPISODE - _digit_count(script)
    add_words = min(900, max(320, deficit * 6))
    story_block = _story_block(stories)

    prompt = f"""
Write a DATA-DUMP add-on for SEGMENT 4 of "The AI Edge" ({date_str}).

NON-NEGOTIABLE:
- Output ONLY dialogue lines labeled ALEX:, JAMIE:, RUFUS:
- Use story DATA POINTS (numbers/dates/amounts must appear).
- Add ~{add_words} words.
- MUST include at least 12 distinct numeric tokens overall.

STORY BLOCK:
{story_block}
""".strip()

    addon = generate_text(prompt, temperature=0.55, max_tokens=1800)
    addon = _sanitize_dialogue_only(addon)

    m = re.search(r"^###\s*SEGMENT\s*5\b", script, flags=re.IGNORECASE | re.MULTILINE)
    if not m:
        script2 = (script.rstrip() + "\n" + addon.strip()).strip()
    else:
        script2 = (script[:m.start()].rstrip() + "\n" + addon.strip() + "\n\n" + script[m.start():].lstrip()).strip()

    min_words, _, max_words = _script_targets()
    if _word_count(script2) > max_words:
        script2 = _trim_script_to_max_words(script2, max_words=max_words)

    return _sanitize_dialogue_only(script2)



def _strip_premature_signoffs(script: str) -> str:
    """
    Remove premature wrap-up / goodbye language from segments 1-4 only.
    Leave segment 5 alone so the real final sign-off still works.
    """
    if not script or "### SEGMENT" not in script:
        return script

    premature_patterns = [
        r"\bthat'?s all for now\b",
        r"\bthat'?s it for (?:today|now)\b",
        r"\buntil next time\b",
        r"\bsee you tomorrow\b",
        r"\bsee you next time\b",
        r"\bthanks for listening\b",
        r"\bthat does it for us\b",
        r"\bwe'?re out\b",
        r"\bgood night\b",
        r"\bcoming up tomorrow\b",
        r"\bwe'?ll be back\b",
        r"\bdon'?t go anywhere\b",
        r"\bafter the break\b",
        r"\bstick with us\b",
        r"\bthat'?s the show\b",
        r"\bthat wraps (?:it|us) up\b",
        r"\bwe'?ll leave it there\b",
        r"\bbottom line\b",
        r"\bthe takeaway(?: here)?\b",
        r"\bthat'?s the takeaway\b",
        r"\bthat'?s where this lands\b",
        r"\bthat'?s what this means\b",
        r"\bwe'?ll see\b",
        r"\btime will tell\b",
    ]
    soft_wrap_patterns = [
        r"\bthat'?s the real takeaway\b",
        r"\bthat'?s the point\b",
        r"\bthat'?s the bottom line\b",
        r"\bnet[- ]net\b",
        r"\band that'?s why this matters\b",
        r"\bso that'?s where we land\b",
        r"\bwe'll be watching that\b",
        r"\bthat'?s where this gets interesting\b",
    ]

    parts = re.split(r"(?=^### SEGMENT\s+\d+\b)", script, flags=re.MULTILINE)
    cleaned_parts = []

    for part in parts:
        match = re.match(r"^### SEGMENT\s+(\d+)\b", part.strip(), flags=re.MULTILINE)
        if not match:
            cleaned_parts.append(part)
            continue

        seg_num = int(match.group(1))
        if seg_num >= 5:
            cleaned_parts.append(part)
            continue

        kept_lines = []
        for line in part.splitlines():
            stripped = line.strip()

            if re.match(r"^(ALEX|JAMIE|RUFUS)\s*:", stripped, flags=re.IGNORECASE):
                spoken = re.sub(r"^(ALEX|JAMIE|RUFUS)\s*:\s*", "", stripped, flags=re.IGNORECASE)
                if any(re.search(pat, spoken, flags=re.IGNORECASE) for pat in premature_patterns):
                    continue

            kept_lines.append(line)

        for idx in range(len(kept_lines) - 1, -1, -1):
            stripped = kept_lines[idx].strip()
            if not re.match(r"^(ALEX|JAMIE|RUFUS)\s*:", stripped, flags=re.IGNORECASE):
                continue
            spoken = re.sub(r"^(ALEX|JAMIE|RUFUS)\s*:\s*", "", stripped, flags=re.IGNORECASE)
            if any(re.search(pat, spoken, flags=re.IGNORECASE) for pat in soft_wrap_patterns):
                del kept_lines[idx]

        cleaned_parts.append("\n".join(kept_lines).rstrip())

    return "\n".join(p for p in cleaned_parts if p is not None).strip() + "\n"


def generate_episode_script(stories: List[Dict[str, str]], sponsors: List[Dict[str, str]], date_str: str) -> str:
    seg_targets = _segment_word_targets()
    seg_mins = [max(300, int(t * 0.82)) for t in seg_targets]

    _safe_print(" >> ✍️ WRITING FULL EPISODE (SEGMENTED)...")
    segments: List[str] = []
    for i in range(1, 6):
        seg = _generate_segment(i, seg_mins[i - 1], seg_targets[i - 1], date_str, stories, sponsors)
        seg = _sanitize_dialogue_only(seg, allowed_speakers={"ALEX", "JAMIE"} if i == 2 else None)
        segments.append(seg)

    script = "\n\n".join(segments).strip()
    script = _sanitize_dialogue_only(script)
    script = enforce_temporal_consistency(script, date_str)
    script = _strip_premature_signoffs(script)
    script = ensure_sponsor_delivery(script, sponsors)
    script = ensure_theledgr_readout(script, stories, date_str)
    script = _append_forwardable_fallbacks_if_needed(script, stories)
    script = enforce_temporal_consistency(script, date_str)

    min_words, _, max_words = _script_targets()
    if _word_count(script) > max_words:
        script = _trim_script_to_max_words(script, max_words=max_words)
    if _word_count(script) < min_words:
        script = _pad_script_to_min_words(script, min_words=min_words, stories=stories, date_str=date_str)

    script = _sanitize_dialogue_only(script)
    script = enforce_temporal_consistency(script, date_str)
    issues = validate_script(script, stories=stories)
    issues.extend(_sponsor_validation_issues(script, sponsors))
    stale_lines = _stale_future_lines(script, date_str)
    if stale_lines:
        issues.append("Episode still contains stale future-year references relative to the episode date.")
    if issues:
        raise RuntimeError("Final script validation failed:\n" + "\n".join(issues))
    return script


# ----------------------------
# DIALOGUE PARSING + AUTO-TRANSITIONS
# ----------------------------
SEGMENT_MARKER_RE = re.compile(r"^###\s*SEGMENT\s*(\d+)\b", re.IGNORECASE)

def iter_dialogue(script: str) -> List[Tuple[str, str]]:
    """
    Parses dialogue into (speaker, text) tuples.
    Also injects a [MUSIC] marker automatically BEFORE segments 2..5 (if enabled),
    so transitions are never forgotten even when the script writer misses them.
    """
    out: List[Tuple[str, str]] = []
    current_speaker: Optional[str] = None
    buf: List[str] = []
    seen_first_segment = False
    last_emitted_was_music = False
    transitions_used = 0

    def flush() -> None:
        nonlocal current_speaker, buf, last_emitted_was_music
        if current_speaker and buf:
            out.append((current_speaker, " ".join(buf).strip()))
            last_emitted_was_music = False
        current_speaker = None
        buf = []

    for raw_line in script.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        mseg = SEGMENT_MARKER_RE.match(line)
        if mseg:
            flush()
            seg_num = int(mseg.group(1))
            if (
                TRANSITION_EVERY_SEGMENT
                and seen_first_segment
                and seg_num in TRANSITION_SEGMENTS
                and transitions_used < TRANSITION_MAX_PER_EPISODE
                and not last_emitted_was_music
            ):
                out.append(("MUSIC", "[MUSIC]"))
                last_emitted_was_music = True
                transitions_used += 1
            seen_first_segment = True
            continue

        if line.upper() == "[MUSIC]":
            flush()
            out.append(("MUSIC", "[MUSIC]"))
            last_emitted_was_music = True
            continue

        m = SPEAKER_RE.match(line)
        if m:
            flush()
            current_speaker = m.group(1).upper()
            buf = [m.group(2).strip()]
            continue

        if current_speaker:
            buf.append(line)

    flush()
    return out



def _tts_merge_max_chars(speaker: str) -> int:
    if (speaker or "").upper() == "JAMIE":
        return JAMIE_TTS_MERGE_MAX_CHARS
    return TTS_MERGE_MAX_CHARS


def _tts_chunk_max_chars(speaker: str) -> int:
    if (speaker or "").upper() == "JAMIE":
        return JAMIE_TTS_CHUNK_MAX_CHARS
    return TTS_CHUNK_MAX_CHARS


def merge_dialogue_for_tts(dialogue: List[Tuple[str, str]], max_chars: int = 2400) -> List[Tuple[str, str]]:
    merged: List[Tuple[str, str]] = []
    cur_spk: Optional[str] = None
    cur_txt: List[str] = []

    def flush() -> None:
        nonlocal cur_spk, cur_txt
        if cur_spk and cur_txt:
            merged.append((cur_spk, "\n".join(cur_txt).strip()))
        cur_spk = None
        cur_txt = []

    for spk, txt in dialogue:
        if spk == "MUSIC":
            flush()
            merged.append(("MUSIC", "[MUSIC]"))
            continue

        if cur_spk is None:
            cur_spk = spk
            cur_txt = [txt]
            continue

        if spk != cur_spk:
            flush()
            cur_spk = spk
            cur_txt = [txt]
            continue

        candidate = ("\n".join(cur_txt) + "\n" + txt).strip()
        speaker_limit = _tts_merge_max_chars(spk)
        current_blob = " ".join(cur_txt)
        sponsor_markers = ("the ledger", "t-h-e-l-e-d-g-r", "subscribe")
        current_is_sponsor = any(marker in current_blob.lower() for marker in sponsor_markers)
        next_is_sponsor = any(marker in (txt or "").lower() for marker in sponsor_markers)
        if current_is_sponsor != next_is_sponsor:
            flush()
            cur_spk = spk
            cur_txt = [txt]
            continue
        force_break = (
            (re.match(r"Number (?:ten|nine|eight|seven|six|five|four|three|two|one) on our countdown:", txt or "", re.I) is not None)
            or (txt or "").startswith("Happy New Year, from all of us at The AI Edge")
            or is_forwardable_line_text(txt)
            or is_forwardable_line_text(current_blob)
            or INTERRUPTION_CUE_RE.search(txt or "") is not None
            or REACTION_CUE_RE.search(txt or "") is not None
            or len(re.findall(r"\b\w+\b", txt or "")) <= 8
        )
        if force_break:
            flush()
            cur_spk = spk
            cur_txt = [txt]
        elif len(candidate) <= speaker_limit:
            cur_txt.append(txt)
        else:
            flush()
            cur_spk = spk
            cur_txt = [txt]

    flush()
    return merged

# ----------------------------
# TTS + STITCHING
# ----------------------------
def chunk_text(s: str, max_chars: int = 2800) -> List[str]:
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= max_chars:
        return [s]
    chunks: List[str] = []
    while len(s) > max_chars:
        cut = s.rfind(". ", 0, max_chars)
        if cut < 600:
            cut = max_chars
        chunks.append(s[:cut].strip())
        s = s[cut:].strip()
    if s:
        chunks.append(s)
    return chunks





def _eleven_can_fallback_speaker(speaker: str) -> bool:
    return ELEVEN_FALLBACK_TO_OPENAI and (speaker or "").upper() in ELEVEN_FALLBACK_SPEAKERS


def _should_fallback_from_eleven_error(err: Exception) -> bool:
    status = None
    response = getattr(err, "response", None)
    if response is not None:
        status = getattr(response, "status_code", None)
    msg = str(err or "").lower()
    hints = [
        "unauthorized", "insufficient", "credit", "quota", "payment",
        "access denied", "voice not found", "forbidden", "account", "subscription"
    ]
    if status in {401, 402, 403, 429}:
        return True
    return any(h in msg for h in hints)


def _activate_eleven_fallback(speaker: str, reason: str = "") -> None:
    global _ELEVEN_FORCE_OPENAI_GLOBAL, _ELEVEN_FALLBACK_NOTICE_EMITTED
    spk = (speaker or "").upper()
    if not _eleven_can_fallback_speaker(spk):
        return
    _ELEVEN_FORCE_OPENAI_GLOBAL = True
    _ELEVEN_FORCE_OPENAI_SPEAKERS.update(ELEVEN_FALLBACK_SPEAKERS)
    if not _ELEVEN_FALLBACK_NOTICE_EMITTED:
        detail = f" ({reason})" if reason else ""
        _safe_print(f"    ⚠️ ElevenLabs unavailable{detail}. Falling back to OpenAI voices for Jamie and Rufus.")
        _ELEVEN_FALLBACK_NOTICE_EMITTED = True


def _speaker_audio_backend(speaker: str) -> str:
    spk = (speaker or "").upper()
    if spk == "ALEX" and ALEX_USE_OPENAI:
        return "openai"
    if spk in _ELEVEN_FORCE_OPENAI_SPEAKERS or (_ELEVEN_FORCE_OPENAI_GLOBAL and _eleven_can_fallback_speaker(spk)):
        return "openai"
    if AUDIO_BACKEND == "eleven":
        if not ELEVEN_API_KEY and _eleven_can_fallback_speaker(spk):
            return "openai"
        return "eleven"
    return "openai"


def _eleven_headers() -> Dict[str, str]:
    if not ELEVEN_API_KEY:
        raise RuntimeError("AI_EDGE_PODCAST_ELEVENLABS is missing. Add it to GitHub Secrets / env.")
    return {
        "xi-api-key": ELEVEN_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }


def _eleven_voice_id(speaker: str) -> str:
    mapping = {
        "ALEX": ELEVEN_VOICE_ID_ALEX,
        "JAMIE": ELEVEN_VOICE_ID_JAMIE,
        "RUFUS": ELEVEN_VOICE_ID_RUFUS,
    }
    voice_id = mapping.get((speaker or "").upper(), "")
    if not voice_id or voice_id.startswith("REPLACE_"):
        raise RuntimeError(f"Missing ElevenLabs voice ID for {speaker}. Set ELEVEN_VOICE_ID_{speaker.upper()} in GitHub Secrets / env.")
    return voice_id


def _eleven_model_id(speaker: str) -> str:
    return {
        "ALEX": ELEVEN_MODEL_ALEX,
        "JAMIE": ELEVEN_MODEL_JAMIE,
        "RUFUS": ELEVEN_MODEL_RUFUS,
    }.get((speaker or "").upper(), "eleven_v3")


def _eleven_voice_settings(speaker: str) -> Dict[str, float | bool]:
    spk = (speaker or "").upper()
    if spk == "ALEX":
        return {
            "stability": ELEVEN_STABILITY_ALEX,
            "similarity_boost": ELEVEN_SIMILARITY_ALEX,
            "style": ELEVEN_STYLE_ALEX,
            "speed": ALEX_SPEED,
            "use_speaker_boost": ELEVEN_USE_SPEAKER_BOOST,
        }
    if spk == "JAMIE":
        return {
            "stability": ELEVEN_STABILITY_JAMIE,
            "similarity_boost": ELEVEN_SIMILARITY_JAMIE,
            "style": ELEVEN_STYLE_JAMIE,
            "speed": JAMIE_SPEED,
            "use_speaker_boost": ELEVEN_USE_SPEAKER_BOOST,
        }
    return {
        "stability": ELEVEN_STABILITY_RUFUS,
        "similarity_boost": ELEVEN_SIMILARITY_RUFUS,
        "style": ELEVEN_STYLE_RUFUS,
        "speed": RUFUS_SPEED,
        "use_speaker_boost": ELEVEN_USE_SPEAKER_BOOST,
    }


def _speech_friendly_text(text: str) -> str:
    s = _strip_meta_prompt_leak(text)
    s = re.sub(r"\s+", " ", s or "").strip()
    s = s.replace("AI", "A.I.")
    s = s.replace("EHR", "E.H.R.")
    s = s.replace("API", "A.P.I.")
    s = s.replace("GPU", "G.P.U.")
    s = s.replace("LLM", "L.L.M.")
    s = s.replace("TheLEDGR", "The Ledger")
    s = re.sub(r"\b(\d+)%\b", lambda m: f"{m.group(1)} percent", s)
    s = re.sub(r"\$(\d+(?:\.\d+)?)\s*([mbMB]?)", lambda m: "$" + m.group(1) + (" " + {"m":"million","b":"billion","M":"million","B":"billion"}.get(m.group(2), "") if m.group(2) else ""), s)
    return s


def _eleven_emotion_tags(speaker: str, text: str) -> str:
    low = (text or "").lower()
    tags: List[str] = []
    if speaker == "ALEX":
        tags.extend(["confident", "energized", "amused", "leaning in"])
        if "?" in low:
            tags.append("challenging")
        if any(k in low for k in ["wait", "come on", "seriously", "no way", "hold on"]):
            tags.append("laughs softly")
        if any(k in low for k in ["lawsuit", "ban", "breach", "security", "warning", "risk"]):
            tags.append("urgent")
        if any(k in low for k in ["billion", "million", "percent", "revenue", "funding", "$"]):
            tags.append("leaning in")
    elif speaker == "JAMIE":
        tags.extend(["warm", "reactive", "bright"])
        if any(k in low for k in ["rufus", "cold", "ridiculous", "dangerous", "wrong", "insane"]):
            tags.append("annoyed exhale")
        if any(k in low for k in ["patient", "nurse", "mental health", "human", "people", "care"]):
            tags.append("concerned")
        if "?" in low or any(k in low for k in ["really", "seriously", "come on"]):
            tags.append("incredulous")
        if any(k in low for k in ["wow", "unbelievable", "really"]):
            tags.append("laughs softly")
    else:
        tags.extend(["dryly", "amused"])
        if any(k in low for k in ["regulation", "export", "china", "policy", "lawsuit", "market"]):
            tags.append("precise")
        if any(k in low for k in ["million", "billion", "percent", "revenue", "valuation"]):
            tags.append("matter-of-fact")
        if "?" in low:
            tags.append("skeptical pause")
    uniq = []
    seen = set()
    for t in tags:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return " ".join(f"[{t}]" for t in uniq[:4])


def _eleven_prompted_text(speaker: str, text: str) -> str:
    # Never append style instructions into spoken text. That can leak meta prompt language into the audio.
    base = _speech_friendly_text(text)
    return base.strip()


def _build_eleven_render_items(dialogue: List[Tuple[str, str]]) -> List[Tuple[str, object]]:
    if AUDIO_BACKEND != "eleven":
        return [(spk, txt) for spk, txt in merge_dialogue_for_tts(dialogue, max_chars=TTS_MERGE_MAX_CHARS)]

    items: List[Tuple[str, object]] = []
    scene: List[Tuple[str, str]] = []
    scene_chars = 0

    def scene_should_render_as_dialogue(scene_lines: List[Tuple[str, str]]) -> bool:
        if not ELEVEN_USE_DIALOGUE_SCENES:
            return False
        if FORCE_INDIVIDUAL_RUFUS_LINES and any(spk == "RUFUS" for spk, _ in scene_lines):
            return False
        if len(scene_lines) < 2:
            return False
        uniq = {spk for spk, _ in scene_lines}
        if len(uniq) < 2:
            return False
        if {_speaker_audio_backend(spk) for spk, _ in scene_lines} != {"eleven"}:
            return False
        joined = " ".join(txt for _, txt in scene_lines)
        if INTERRUPTION_CUE_RE.search(joined) or REACTION_CUE_RE.search(joined):
            return False
        if any(len(re.findall(r"\b\w+\b", txt or "")) <= 10 for _, txt in scene_lines):
            return False
        return True

    def flush_scene() -> None:
        nonlocal scene, scene_chars
        if not scene:
            return
        if scene_should_render_as_dialogue(scene):
            items.append(("SCENE", list(scene)))
        else:
            for spk, txt in scene:
                items.append((spk, txt))
        scene = []
        scene_chars = 0

    for spk, txt in dialogue:
        if spk == "MUSIC":
            flush_scene()
            items.append(("MUSIC", "[MUSIC]"))
            continue

        txt = (txt or "").strip()
        if not txt:
            continue

        if _speaker_audio_backend(spk) != "eleven":
            flush_scene()
            items.append((spk, txt))
            continue

        projected = scene_chars + len(txt)
        if scene and (len(scene) >= ELEVEN_SCENE_MAX_TURNS or projected > ELEVEN_SCENE_MAX_CHARS):
            flush_scene()

        scene.append((spk, txt))
        scene_chars += len(txt)

    flush_scene()
    return items


def _render_spoken_chunk_to_file(text: str, speaker: str, out_path: Path) -> None:
    if _speaker_audio_backend(speaker) == "eleven":
        _eleven_tts_to_file(text, speaker, out_path)
    else:
        tts_to_file(text, speaker, out_path)


def _fallback_scene_to_individual_lines(scene: List[Tuple[str, str]], out_path: Path) -> None:
    rendered: List[AudioSegment] = []
    pause = AudioSegment.silent(duration=max(80, ELEVEN_SCENE_PAUSE_MS))
    for idx, (speaker, text) in enumerate(scene, start=1):
        tmp_path = out_path.parent / f"{out_path.stem}_fallback_{idx:02d}.mp3"
        _render_spoken_chunk_to_file(text, speaker, tmp_path)
        post_process_tts_mp3(tmp_path)
        rendered.append(AudioSegment.from_file(tmp_path))
        if idx < len(scene):
            rendered.append(pause)
    combined = AudioSegment.empty()
    for seg in rendered:
        combined += seg
    combined.export(out_path, format="mp3", bitrate="192k")


def _eleven_dialogue_to_file(scene: List[Tuple[str, str]], out_path: Path) -> None:
    inputs = []
    for speaker, text in scene:
        inputs.append({
            "text": _eleven_prompted_text(speaker, text),
            "voice_id": _eleven_voice_id(speaker),
        })

    payload = {
        "inputs": inputs,
        "model_id": "eleven_v3",
        "apply_text_normalization": "auto",
    }
    url = f"https://api.elevenlabs.io/v1/text-to-dialogue?output_format={ELEVEN_OUTPUT_FORMAT}"
    last_err = None
    for attempt in range(1, TTS_RETRIES + 1):
        try:
            r = requests.post(url, headers=_eleven_headers(), json=payload, timeout=240)
            r.raise_for_status()
            out_path.write_bytes(r.content)
            return
        except Exception as e:
            last_err = e
            if any(_eleven_can_fallback_speaker(spk) for spk, _ in scene) and _should_fallback_from_eleven_error(e):
                first_spk = next((spk for spk, _ in scene if _eleven_can_fallback_speaker(spk)), "JAMIE")
                _activate_eleven_fallback(first_spk, reason="credits/auth")
                _fallback_scene_to_individual_lines(scene, out_path)
                return
            sleep_s = min(12, 2 * attempt)
            _safe_print(f"    ⚠️ ElevenLabs dialogue render failed (attempt {attempt}/{TTS_RETRIES}): {e} — retrying in {sleep_s:.1f}s")
            time.sleep(sleep_s)
    raise RuntimeError(f"ElevenLabs dialogue render failed after {TTS_RETRIES} retries: {last_err}")


def _mix_brand_bed_if_needed(voice_path: Path, text: str, speaker: str, out_path: Path) -> bool:
    # Editorial speech and sponsor reads stay dry. Topic keywords are not a
    # sound-design brief; they must not turn ordinary news into suspense.
    return False

def _eleven_tts_to_file(text: str, speaker: str, out_path: Path) -> None:
    voice_id = _eleven_voice_id(speaker)
    model_id = _eleven_model_id(speaker)
    payload = {
        "text": _eleven_prompted_text(speaker, text),
        "model_id": model_id,
        "voice_settings": _eleven_voice_settings(speaker),
    }
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format={ELEVEN_OUTPUT_FORMAT}"
    last_err = None
    for attempt in range(1, TTS_RETRIES + 1):
        try:
            r = requests.post(url, headers=_eleven_headers(), json=payload, timeout=180)
            r.raise_for_status()
            out_path.write_bytes(r.content)
            return
        except Exception as e:
            last_err = e
            if _eleven_can_fallback_speaker(speaker) and _should_fallback_from_eleven_error(e):
                _activate_eleven_fallback(speaker, reason="credits/auth")
                tts_to_file(text, speaker, out_path)
                return
            sleep_s = min(12, 2 * attempt)
            _safe_print(f"    ⚠️ ElevenLabs TTS failed for {speaker} (attempt {attempt}/{TTS_RETRIES}): {e} — retrying in {sleep_s:.1f}s")
            time.sleep(sleep_s)
    raise RuntimeError(f"ElevenLabs TTS failed for {speaker} after {TTS_RETRIES} retries: {last_err}")


def _generate_sound_effect_file(prompt: str, out_path: Path, *, duration_seconds: float | None = None, loop: bool = False, prompt_influence: float = 0.35) -> None:
    payload = {
        "text": prompt,
        "model_id": "eleven_text_to_sound_v3",
        "loop": loop,
        "prompt_influence": prompt_influence,
    }
    if duration_seconds is not None:
        payload["duration_seconds"] = duration_seconds
    url = "https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_128"
    r = requests.post(url, headers=_eleven_headers(), json=payload, timeout=180)
    r.raise_for_status()
    out_path.write_bytes(r.content)


def ensure_audio_brandkit() -> None:
    if AUDIO_BACKEND != "eleven":
        return
    if not AUTO_BUILD_AUDIO_BRANDKIT and not REBUILD_AUDIO_BRANDKIT:
        return

    manifest = {}
    if AUDIO_BRANDKIT_MANIFEST.exists():
        try:
            manifest = json.loads(AUDIO_BRANDKIT_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    spec = {
        str(BRANDKIT_SFX_DIR / "intro_sting_brand.mp3"): {
            "prompt": "premium hi-tech podcast intro sting, sleek synth pulse, dark blue tech energy, cinematic and restrained, confident, no bells, no chimes, no piano, 2.4 seconds",
            "duration": 2.8,
            "loop": False,
        },
        str(BRANDKIT_SFX_DIR / "segment_transition_brand.mp3"): {
            "prompt": "tight premium hi-tech podcast transition sting, modern synth pulse, clean digital motion, no bells, no chimes, 0.8 seconds",
            "duration": 1.2,
            "loop": False,
        },
        str(BRANDKIT_SFX_DIR / "danger_sting_brand.mp3"): {
            "prompt": "short hi-tech danger sting for regulation, lawsuit or security story, restrained but tense, no bells, no chimes, 0.9 seconds",
            "duration": 1.1,
            "loop": False,
        },
        str(BRANDKIT_BEDS_DIR / "suspense_bed_loop.mp3"): {
            "prompt": "premium hi-tech suspense bed for AI podcast, low synth pulse, sleek dark texture, cinematic but restrained, no melody, no bells, seamless loop",
            "duration": 8.0,
            "loop": True,
        },
        str(BRANDKIT_BEDS_DIR / "human_concern_bed_loop.mp3"): {
            "prompt": "soft emotional underscore for human stakes in a hi-tech podcast, restrained, warm tension, modern synth texture, no bells, seamless loop",
            "duration": 8.0,
            "loop": True,
        },
        str(BRANDKIT_BEDS_DIR / "sponsor_bed_loop.mp3"): {
            "prompt": "subtle premium sponsor bed for business intelligence podcast, clean, understated, modern synth pulse, no bells, seamless loop",
            "duration": 6.0,
            "loop": True,
        },
        str(BRANDKIT_SFX_DIR / "outro_theme_brand.mp3"): {
            "prompt": "premium hi-tech podcast outro music, sleek modern synths, cinematic but restrained, polished ending theme, no bells, no piano, 10 seconds",
            "duration": 10.0,
            "loop": False,
        },
    }

    changed = False
    for path_str, meta in spec.items():
        p = Path(path_str)
        if p.exists() and not REBUILD_AUDIO_BRANDKIT:
            continue
        try:
            _safe_print(f" >> 🎛️ BRANDKIT: generating {p.name}...")
            _generate_sound_effect_file(meta["prompt"], p, duration_seconds=meta["duration"], loop=meta["loop"])
            manifest[p.name] = meta
            changed = True
        except Exception as e:
            _safe_print(f"    ⚠️ Brandkit generation failed for {p.name}: {e}")
    if changed:
        AUDIO_BRANDKIT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

def _voice_speed(speaker: str) -> float:
    return {
        "ALEX": ALEX_SPEED,
        "JAMIE": JAMIE_SPEED,
        "RUFUS": RUFUS_SPEED,
    }.get(speaker.upper(), 1.0)


def _voice_gain_db(speaker: str) -> float:
    return {
        "ALEX": ALEX_GAIN_DB,
        "JAMIE": JAMIE_GAIN_DB,
        "RUFUS": RUFUS_GAIN_DB,
    }.get(speaker.upper(), 0.0)


def tts_to_file(text: str, speaker: str, out_path: Path) -> None:
    speaker = speaker.upper()
    model = VOICE_MODEL_MAP.get(speaker, OPENAI_TTS_MODEL)
    voice = VOICE_MAP.get(speaker, "onyx")
    instructions = VOICE_INSTRUCTIONS.get(speaker, "").strip()

    last_err = None
    for attempt in range(1, TTS_RETRIES + 1):
        try:
            if model == "gpt-4o-mini-tts" and instructions:
                with openai_client.audio.speech.with_streaming_response.create(
                    model=model,
                    voice=voice,
                    input=text,
                    instructions=instructions,
                ) as resp:
                    resp.stream_to_file(str(out_path))
            else:
                with openai_client.audio.speech.with_streaming_response.create(
                    model=model,
                    voice=voice,
                    input=text,
                ) as resp:
                    resp.stream_to_file(str(out_path))
            return
        except Exception as e:
            last_err = e
            sleep_s = min(10, 1.5 * attempt)
            _safe_print(f"    ⚠️ TTS failed for {speaker} (attempt {attempt}/{TTS_RETRIES}): {e} — retrying in {sleep_s:.1f}s")
            time.sleep(sleep_s)
    raise RuntimeError(f"TTS failed for {speaker} after {TTS_RETRIES} retries: {last_err}")


def apply_speed_ffmpeg(in_path: Path, out_path: Path, speed: float) -> None:
    if abs(speed - 1.0) < 1e-6:
        shutil.copyfile(in_path, out_path)
        return
    if not _has_ffmpeg():
        raise RuntimeError("ffmpeg not found; required for JAMIE speed adjustment.")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(in_path),
        "-filter:a", f"atempo={speed:.4f}",
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        str(out_path),
    ]
    _run(cmd)


def stitch_with_ffmpeg(file_list: List[Path], out_path: Path) -> None:
    concat_txt = out_path.parent / f"concat_{uuid.uuid4().hex}.txt"

    def esc(p: Path) -> str:
        s = str(p)
        return s.replace("'", "'\\''")

    concat_txt.write_text("\n".join([f"file '{esc(p)}'" for p in file_list]), encoding="utf-8")

    cmd = [
        "ffmpeg", "-y",
        "-fflags", "+genpts",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_txt),
        "-af", "aresample=async=1:first_pts=0",
        "-avoid_negative_ts", "make_zero",
        "-c:a", "libmp3lame",
        "-b:a", "192k",
        str(out_path),
    ]
    _run(cmd)

    try:
        concat_txt.unlink()
    except Exception:
        pass


def stitch_with_pydub(file_list: List[Path], out_path: Path) -> None:
    if not _has_ffmpeg():
        raise RuntimeError("ffmpeg not found in runner (required by pydub decode).")
    combined = AudioSegment.empty()
    for p in file_list:
        seg = AudioSegment.from_file(p)
        if len(combined) == 0 or CROSSFADE_MS <= 0:
            combined += seg
        else:
            combined = combined.append(seg, crossfade=min(CROSSFADE_MS, len(seg), len(combined)))
    combined.export(out_path, format="mp3", bitrate="192k")


def stitch_audio(file_list: List[Path], out_path: Path) -> None:
    if STITCH_METHOD == "ffmpeg":
        stitch_with_ffmpeg(file_list, out_path)
    else:
        stitch_with_pydub(file_list, out_path)


# ----------------------------
# MARKETING (best-effort)
# ----------------------------
def run_marketing_pipeline() -> None:
    if not RUN_MARKETING_ASSETS:
        _safe_print(" >> 📣 MARKETING: disabled (RUN_MARKETING_ASSETS=false)")
        return

    _safe_print(" >> 📣 MARKETING: generating assets (best-effort)...")
    for script_name in ["marketing_engine.py", "generate_social.py", "animate_social.py", "animate_hook.py"]:
        p = BASE_DIR / script_name
        if p.exists():
            _safe_print(f"    → running {script_name}")
            _run([sys.executable, str(p)], fail_ok=True)

    if PUBLISH_SOCIAL:
        pub = BASE_DIR / "social_publisher.py"
        if pub.exists():
            _safe_print("    → publishing social (PUBLISH_SOCIAL=true)")
            _run([sys.executable, str(pub)], fail_ok=True)


def _hashtags_from_stories(stories: List[Dict[str, str]], max_tags: int = 6) -> str:
    tags: List[str] = ["#AI", "#TheAIEdge"]
    bucket_tags = {"health_ai": "#HealthAI", "ai_tools": "#AITools", "ai_code": "#AICode", "ai_agents": "#AIAgents", "topline": "#AINews"}
    for s in stories[:5]:
        tag = bucket_tags.get(_normalize_vertical_bucket(s.get("bucket", "")))
        if tag:
            tags.append(tag)
    entities: List[str] = []
    for s in stories[:5]:
        if isinstance(s.get("key_entities"), list):
            entities.extend([str(x).strip() for x in s.get("key_entities") if str(x).strip()])
        entities.extend(re.findall(r"\b[A-Z][A-Za-z0-9]+\b", (s.get("headline") or "")))
    for ent in entities:
        cleaned = re.sub(r"[^A-Za-z0-9]", "", ent).lower()
        if cleaned in MAJOR_HASHTAG_ALLOWLIST:
            tags.append(MAJOR_HASHTAG_ALLOWLIST[cleaned])
    seen = set()
    uniq: List[str] = []
    for t in tags:
        if not t or t in seen:
            continue
        seen.add(t)
        uniq.append(t)
    return " ".join(uniq[:max_tags])



def _smart_trim_text(text: str, max_len: int) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip().strip(" -—:|,")
    if len(cleaned) <= max_len:
        return cleaned
    cut_zone = cleaned[: max_len + 1]
    cut = max(cut_zone.rfind(" — "), cut_zone.rfind(" | "), cut_zone.rfind(": "), cut_zone.rfind(", "), cut_zone.rfind(" "))
    if cut < int(max_len * 0.65):
        cut = max_len
    return cleaned[:cut].rstrip(" -—:|,")


def _clean_packaging_text(text: str, max_len: int) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    cleaned = re.sub(r"\|\s*(news and statistics|news|statistics).*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\|\s*(ai infrastructure).*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip(" -—:|")
    cleaned = re.sub(r"\bcomes into view\b", "is here", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bcould jump-start\b", "could reshape", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bintroducing\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -—:|,")
    cleaned = re.sub(r"\b(?:comes into|comes|is|and|or|to|for|with|into|from|of|the|a|an)$", "", cleaned, flags=re.IGNORECASE).strip(" -—:|,")
    return _smart_trim_text(cleaned, max_len)



def _title_support_phrase(top_story: Dict[str, str], title_style: str) -> str:
    # Kept for backward compatibility; v2.24 titles are generated by _podcast_native_title.
    return ""


def _headline_title_core(top_story: Dict[str, str]) -> str:
    headline = _clean_packaging_text((top_story.get("headline") or "AI Just Moved").strip(), 82)
    headline = re.sub(r"\bcomes into\.?$", "is here", headline, flags=re.IGNORECASE)
    headline = re.sub(r"\b(?:and|or|with|into|to|for)\.?$", "", headline, flags=re.IGNORECASE).strip(" -—:|,")
    if not headline:
        headline = "AI Just Moved"
    return headline


def _dominant_entity_label(story: Dict[str, str]) -> str:
    ent = _story_entity_key(story)
    labels = {
        "microsoft": "Microsoft", "openai": "OpenAI", "anthropic": "Anthropic", "google": "Google",
        "meta": "Meta", "amazon": "Amazon", "nvidia": "NVIDIA", "apple": "Apple", "tesla": "xAI",
    }
    return labels.get(ent, ent.title() if ent else "AI")


def _podcast_native_title(stories: List[Dict[str, str]], title_style: str, date_str: str) -> str:
    top = stories[0] if stories else {}
    core = _headline_title_core(top)
    bucket = _normalize_vertical_bucket(top.get("bucket", ""))
    entity = _dominant_entity_label(top)
    blob = _story_blob(top).lower() if "_story_blob" in globals() else core.lower()
    if "health" in bucket or any(x in blob for x in ["clinical", "hospital", "patient", "fda", "diagnosis"]):
        title = f"{entity} Pushes AI Into Healthcare — And the Liability Fight Begins"
    elif any(x in blob for x in ["security", "breach", "exploit", "vulnerability"]):
        title = "AI Agents Are Now a Security Problem, Not a Productivity Feature"
    elif any(x in blob for x in ["chip", "gpu", "nvidia", "datacenter", "data center", "compute"]):
        title = "The AI Compute Fight Is Becoming the Real Platform War"
    elif any(x in blob for x in ["lawsuit", "regulation", "antitrust", "ban", "fda", "ftc", "sec"]):
        title = "The AI Boom Just Hit Its Accountability Phase"
    elif any(x in blob for x in ["agent", "workflow", "copilot", "orchestration"]):
        title = "The AI Agent Stack Is Becoming a Land Grab"
    elif any(x in blob for x in ["model", "benchmark", "frontier", "openai", "anthropic", "deepmind"]):
        title = "The Model War Is Moving From Chatbots to Control"
    else:
        title = f"{core} — The Power Shift Under the Headline"
    title = _repair_episode_title(title, stories)
    return _smart_trim_text(title, max(42, EPISODE_META_MAX_TITLE - (len(f" — {date_str}") if APPEND_DATE_TO_TITLE else 0)))


def _repair_episode_title(title: str, stories: List[Dict[str, str]]) -> str:
    t = re.sub(r"\s+", " ", title or "").strip(" -—:|,")
    t = re.sub(r"\|\s*(?:What Changes Next|What It Means|The Operator Consequence|Why Tomorrow Gets Harder)\s*$", "", t, flags=re.IGNORECASE).strip(" -—:|,")
    t = re.sub(r"\bcomes into\.?$", "is here", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(?:and|or|with|into|to|for)\.?$", "", t, flags=re.IGNORECASE).strip(" -—:|,")
    if BAD_TITLE_FRAGMENT_RE.search(t) or len(t) < 24:
        top = stories[0] if stories else {}
        bucket = _normalize_vertical_bucket(top.get("bucket", ""))
        if bucket == "health_ai":
            t = "AI Healthcare Is Moving Faster Than the Rules Around It"
        elif bucket == "ai_code":
            t = "AI Coding Tools Are Turning Into a Developer Power Shift"
        elif bucket == "ai_agents":
            t = "AI Agents Are Moving From Demos to Control"
        else:
            t = "The AI Story Everyone Misread Today"
    return _smart_trim_text(t, EPISODE_META_MAX_TITLE)


def _compose_episode_title(stories: List[Dict[str, str]], title_style: str, date_str: str) -> str:
    return _podcast_native_title(stories, title_style, date_str)


def _packaging_consequence_line(top_story: Dict[str, str]) -> str:
    bucket = _normalize_vertical_bucket(top_story.get("bucket", ""))
    blob = _story_blob(top_story).lower() if "_story_blob" in globals() else (top_story.get("headline") or "").lower()
    if bucket == "health_ai" or any(x in blob for x in ["clinical", "hospital", "patient", "diagnosis"]):
        return "The headline is healthcare AI. The real story is who carries the liability when software starts shaping care."
    if bucket == "ai_code" or any(x in blob for x in ["developer", "github", "code", "repo"]):
        return "The headline is a developer tool. The real story is how much judgment teams are willing to outsource."
    if any(x in blob for x in ["security", "breach", "exploit", "vulnerability"]):
        return "The headline is an AI feature. The real story is the new attack surface it creates."
    if any(x in blob for x in ["agent", "workflow", "copilot", "orchestration"]):
        return "The headline is agents. The real story is who controls the permission layer when AI starts acting."
    if any(x in blob for x in ["chip", "gpu", "datacenter", "compute"]):
        return "The headline is infrastructure. The real story is who can afford intelligence at scale."
    return "The headline tells you what happened. The real story is who gained leverage and who has to react tomorrow."


def _make_show_notes_hook(top_story: Dict[str, str]) -> str:
    title = _headline_title_core(top_story)
    consequence = _packaging_consequence_line(top_story)
    hook = f"{title}. {consequence}"
    hook = re.sub(r"\s+", " ", hook).strip()
    if BAD_MARKETING_OPENERS_RE.search(hook) or BAD_TITLE_FRAGMENT_RE.search(hook):
        hook = consequence
    return _smart_trim_text(hook, 260)


def _marketing_hook_from_stories(stories: List[Dict[str, str]]) -> str:
    top = stories[0] if stories else {}
    consequence = _packaging_consequence_line(top)
    if "permission layer" in consequence:
        return "AI agents are not becoming software features. They are becoming permission layers."
    if "liability" in consequence:
        return "The question is no longer whether AI can help. It is who gets blamed when it is wrong."
    if "attack surface" in consequence:
        return "Every AI agent that can act also becomes a new thing that can break."
    if "intelligence at scale" in consequence:
        return "The AI race is not just models anymore. It is power, chips, and who can afford the next answer."
    return "Most AI coverage stops at the headline. The real story is who just gained leverage."

def build_episode_show_notes(
    tracking: Dict[str, str],
    pack: Dict[str, str],
    stories: List[Dict[str, str]],
) -> str:
    cta_url = PUBLIC_SUBSCRIBE_URL
    story_bullets = "\n".join([f"• {_story_display_headline(s)}" for s in stories[:3]])
    tomorrow_tease = (pack.get("tomorrow_tease") or "Tomorrow's winners will be the operators who saw the second-order consequence first.").strip()
    tomorrow_tease = re.sub(r"^Tomorrow(?:\s+tension)?\s*:\s*", "", tomorrow_tease, flags=re.IGNORECASE)
    episode_blurb = (pack.get("episode_blurb") or "Alex, Jamie, and Rufus break down what matters, what changes tomorrow, where the real stakes are, and the lines you will want to send to somebody else.").strip()
    hook = (pack.get("show_notes_hook") or episode_blurb).strip()
    public_title = (pack.get("spotify_title") or pack.get("title") or pack.get("yt_title") or "").strip()
    discovery_open = f"{public_title.rstrip(chr(46) + chr(33) + chr(63))}. {hook}" if public_title and public_title.lower() not in hook.lower() else hook
    listener_question = (pack.get("listener_question") or "Which part of today's AI story changes your next decision?").strip()
    parts = [
        discovery_open,
        "",
        "What we covered:",
        story_bullets,
        "",
        "Three distinct AI stories, with lively debate, useful discoveries and practical takeaways.",
        "",
        f"Listener question: {listener_question} Tell us in the Spotify comments.",
        "",
        f"What to watch next: {tomorrow_tease}",
        "",
        episode_blurb,
        "",
        "What changed. Who wins. What you do next.",
        "",
        "Follow The AI Edge on Spotify for new weekday episodes. Send this one to a friend or coworker who could use it.",
        "",
        "This episode is brought to you by TheLEDGR — decision-grade AI signal for people who cannot afford to be late.",
        f"Subscribe to TheLEDGR: {cta_url}",
        "If AI affects your work, your team, your company, your product roadmap, or your career, you should be reading TheLEDGR.",
        "TheLEDGR helps you make better decisions faster, cut through noise, and walk into your day sharper.",
    ]
    return "\n".join(parts).strip()


def generate_marketing_pack(
    stories: List[Dict[str, str]],
    date_str: str,
    listen_url: str,
    tracking: Optional[Dict[str, str]] = None,
    experiments: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    tracking = tracking or {}
    experiments = experiments or {}
    ordered = order_stories_for_episode(stories[:5])
    top_story = ordered[0] if ordered else {}
    title_style = experiments.get("title_style", "operator_consequence")
    cta_style = experiments.get("cta_style", "operator")
    top_headline = _headline_title_core(top_story)
    top_data = " | ".join([str(x).strip() for x in _data_points_without_dates_only(top_story)[:3]])
    subscribe_url = PUBLIC_SUBSCRIBE_URL
    listen_cta = tracking.get("listen", listen_url)
    hashtags = _hashtags_from_stories(ordered, max_tags=6)
    yt_title = _compose_episode_title(ordered, title_style, date_str)
    if cta_style == "career":
        cta_line = f"If AI can affect your role, your team, or your next promotion, subscribe to TheLEDGR: {subscribe_url}"
    elif cta_style == "contrarian":
        cta_line = f"Most people will read the headline and miss the consequence. TheLEDGR is for the people who do not. Subscribe: {subscribe_url}"
    else:
        cta_line = f"If AI affects your work, subscribe to TheLEDGR for decision-grade signal: {subscribe_url}"
    fallback_hook = _smart_trim_text(_marketing_hook_from_stories(ordered), 96)
    story_bullets = "\n".join([f"• {_story_display_headline(s)}" for s in ordered[:5]])
    tomorrow_tease = next((s.get("tomorrow_hook", "").strip() for s in ordered if (s.get("tomorrow_hook") or "").strip()), "Tomorrow's winners will be the operators who saw the second-order consequence first.")
    show_notes_hook = _make_show_notes_hook(top_story)
    return {
        "hook": fallback_hook,
        "tweet1": f"{fallback_hook}\n\nListen: {listen_cta}",
        "tweet2": f"Headlines tell you what launched. TheLEDGR tells you what it changes.\n\n{cta_line}\n\n{hashtags}",
        "yt_title": yt_title,
        "yt_description": (f"{show_notes_hook}\n\n" f"What we covered:\n{story_bullets}\n\n" f"Key data: {top_data or 'See full episode for the facts and consequence chain.'}\n\n" f"{cta_line}")[:1200],
        "show_notes": (f"{show_notes_hook}\n\n" f"What we covered:\n{story_bullets}\n\n" f"Tomorrow tension: {tomorrow_tease}\n\n" f"{cta_line}"),
        "show_notes_hook": show_notes_hook,
        "episode_blurb": "Alex, Jamie, and Rufus break down what matters, what changes tomorrow, where the real stakes are, and the lines you will want to send to somebody else.",
        "tomorrow_tease": tomorrow_tease,
        "seo_keywords": "AI news, enterprise AI, AI agents, health AI, AI tools, AI coding, AI strategy",
        "hashtags": hashtags,
    }


# ----------------------------
# TRANSCRIPT, CHAPTERS + AUDIO QA
# ----------------------------
def _write_episode_companion_files(
    script: str,
    date_str: str,
    title: str,
    duration_seconds: int,
    timeline: Optional[Dict[str, object]] = None,
) -> Dict[str, str]:
    """Create zero-cost, podcast-native accessibility and navigation assets."""
    transcript_path = AUDIO_DIR / f"podcast_{date_str}.txt"
    chapters_path = AUDIO_DIR / f"podcast_{date_str}.chapters.json"

    transcript_lines = [title, date_str, ""]
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper() == "[MUSIC]":
            transcript_lines.append("[Intro music]")
        elif SEGMENT_MARKER_RE.match(line):
            transcript_lines.extend(["", re.sub(r"^###\s*", "", line).strip(), ""])
        elif SPEAKER_RE.match(line):
            transcript_lines.append(line)
    transcript_path.write_text("\n".join(transcript_lines).strip() + "\n", encoding="utf-8")

    segments: List[Dict[str, object]] = []
    current: Optional[Dict[str, object]] = None
    for raw in (script or "").splitlines():
        line = raw.strip()
        match = re.match(r"^###\s*SEGMENT\s*([1-5])\s*(?:[—:-]\s*)?(.*)$", line, re.IGNORECASE)
        if match:
            current = {
                "number": int(match.group(1)),
                "title": (match.group(2).strip() or f"Segment {match.group(1)}"),
                "words": 0,
            }
            segments.append(current)
            continue
        spoken = SPEAKER_RE.match(line)
        if current is not None and spoken:
            current["words"] = int(current.get("words") or 0) + len(spoken.group(2).split())

    total_words = sum(int(row.get("words") or 0) for row in segments) or 1
    content_seconds = max(1.0, float(duration_seconds) - min(float(OUTRO_MS) / 1000.0, 20.0))
    elapsed_words = 0
    measured_starts = {
        int(row["segment"]): float(row["start"])
        for row in (timeline or {}).get("rows", []) if row["kind"] == "segment"
    }
    chapters: List[Dict[str, object]] = []
    for row in segments:
        start = 0.0 if not chapters else round(content_seconds * elapsed_words / total_words, 3)
        start = measured_starts.get(int(row["number"]), start)
        chapters.append({
            "startTime": start,
            "title": f"{row['number']}. {row['title']}",
        })
        elapsed_words += int(row.get("words") or 0)
    if duration_seconds > 0:
        outro_start = next((float(row["start"]) for row in (timeline or {}).get("rows", []) if row["kind"] == "outro"), content_seconds)
        chapters.append({"startTime": round(outro_start, 3), "title": "Outro"})
    chapters_path.write_text(
        json.dumps({"version": "1.2.0", "chapters": chapters}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "transcript": transcript_path.name,
        "chapters": chapters_path.name,
    }


def _write_audio_qa_report(
    final_audio: AudioSegment,
    script: str,
    *,
    intro_present: bool,
    outro_present: bool,
    timeline: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Verify the navigational audio layer without making another model/TTS call."""
    music_markers = sum(1 for speaker, _ in iter_dialogue(script) if speaker == "MUSIC")
    transition_measurements = measured_transition_checks(final_audio, timeline or {})
    transition_count = sum(row["audible_level"] for row in transition_measurements)
    tail_ms = min(len(final_audio), max(4000, min(8000, OUTRO_MS)))
    tail = final_audio[-tail_ms:] if tail_ms else AudioSegment.silent(duration=1)
    tail_dbfs = round(float(tail.dBFS), 2) if tail.dBFS != float("-inf") else -120.0

    windows = []
    for offset in range(0, len(final_audio), 500):
        level = final_audio[offset:offset + 500].dBFS
        if level != float("-inf") and level > -55:
            windows.append(float(level))
    windows.sort()
    if len(windows) >= 5:
        low = windows[max(0, int(len(windows) * 0.10) - 1)]
        high = windows[min(len(windows) - 1, int(len(windows) * 0.90))]
        dynamic_range_db = round(high - low, 2)
    else:
        dynamic_range_db = 0.0

    expected_transitions = min(
        TRANSITION_MAX_PER_EPISODE,
        len({2, 3, 4, 5}.intersection(TRANSITION_SEGMENTS)),
    ) if TRANSITION_EVERY_SEGMENT else 0
    passed = bool(
        intro_present
        and outro_present
        and transition_count >= expected_transitions
        and tail_dbfs >= -32.0
    )
    report: Dict[str, object] = {
        "version": "the-ai-edge-audio-qa-v1",
        "passed": passed,
        "intro_present": intro_present,
        "outro_present": outro_present,
        "outro_tail_dbfs": tail_dbfs,
        "outro_tail_minimum_dbfs": -32.0,
        "transition_count": transition_count,
        "script_transition_markers": max(0, music_markers - 1),
        "transition_measurements": transition_measurements,
        "expected_transition_count": expected_transitions,
        "estimated_program_dynamic_range_db": dynamic_range_db,
        "note": "Completed audio is preserved on failure; this report never triggers a second paid render.",
    }
    AUDIO_QA_REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


# ----------------------------
# RSS FEED WRITER
# ----------------------------
def _active_cover_image_url(episode_date=None) -> str:
    from yearend_countdown import DATES as yearend_dates
    if episode_date in yearend_dates and (BASE_DIR / "assets/rss/cover_trio_master.png").is_file():
        return "https://raw.githubusercontent.com/aisimplify333/Daily-ai-News/main/assets/rss/cover_trio_master.png"
    env_url = os.getenv("PODCAST_COVER_IMAGE_URL", "").strip()
    if env_url:
        return env_url
    try:
        manifest = json.loads((BASE_DIR / "assets" / "cover_rotation_manifest.json").read_text(encoding="utf-8"))
        selected = str(manifest.get("selected_cover") or "").strip().lstrip("/")
        if episode_date and manifest.get("rotation_pattern"):
            from discovery_art import monthly_cover
            date = datetime.date.fromisoformat(episode_date)
            if not (manifest.get("manual_override") and manifest.get("month") == date.month
                    and manifest.get("updated_utc", "")[:4] == str(date.year)):
                selected = monthly_cover(episode_date, BASE_DIR).as_posix()
        if selected:
            from discovery_art import rss_cover
            selected = rss_cover(Path(selected), BASE_DIR).as_posix()
            return f"https://raw.githubusercontent.com/aisimplify333/Daily-ai-News/main/{selected}"
    except Exception:
        pass
    return RSS_SETTINGS["image"]

def update_feed_xml(meta: Dict) -> None:
    import xml.etree.ElementTree as ET
    from urllib.parse import quote

    ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
    ATOM_NS = "http://www.w3.org/2005/Atom"
    PODCAST_NS = "https://podcastindex.org/namespace/1.0"

    ET.register_namespace("itunes", ITUNES_NS)
    ET.register_namespace("atom", ATOM_NS)
    ET.register_namespace("podcast", PODCAST_NS)

    def rfc2822_from_date(datestr: str) -> str:
        try:
            dtx = datetime.datetime.strptime(datestr, "%Y-%m-%d")
            # A ready current edition must not be future-dated to noon UTC.
            # Historical archive fallback dates remain unchanged.
            from zoneinfo import ZoneInfo
            now = datetime.datetime.now(datetime.timezone.utc)
            if dtx.date() == now.astimezone(ZoneInfo("America/New_York")).date():
                dtx = now
            else:
                dtx = dtx.replace(hour=12, minute=0, second=0, tzinfo=datetime.timezone.utc)
        except Exception:
            dtx = datetime.datetime.now(datetime.timezone.utc)
        return dtx.strftime("%a, %d %b %Y %H:%M:%S -0000")

    def rfc2822_now() -> str:
        dtx = datetime.datetime.now(datetime.timezone.utc)
        return dtx.strftime("%a, %d %b %Y %H:%M:%S -0000")

    def safe_url_join(base: str, filename: str) -> str:
        return base.rstrip("/") + "/" + quote(filename)

    def is_valid_episode_filename(name: str) -> bool:
        return bool(STRICT_EPISODE_FILENAME_RE.match(name or ""))

    def file_ok_for_feed(p: Path) -> bool:
        try:
            return p.exists() and p.stat().st_size >= MIN_MP3_BYTES_FEED
        except Exception:
            return False


    def make_item(title: str, description: str, audio_filename: str, pubdate_rfc2822: str,
                  duration_seconds: int = 0) -> ET.Element:
        item = ET.Element("item")
        ET.SubElement(item, "title").text = (title or "")[:EPISODE_META_MAX_TITLE]
        ET.SubElement(item, "description").text = (description or "")[:8000]
        ET.SubElement(item, f"{{{ITUNES_NS}}}summary").text = (description or "")[:8000]

        audio_url = safe_url_join(AUDIO_BASE_URL, audio_filename)
        guid_el = ET.SubElement(item, "guid")
        guid_el.set("isPermaLink", "false")
        guid_el.text = audio_url

        ET.SubElement(item, "pubDate").text = pubdate_rfc2822

        enclosure = ET.SubElement(item, "enclosure")
        enclosure.set("url", audio_url)
        enclosure.set("type", "audio/mpeg")
        try:
            length_bytes = int((AUDIO_DIR / audio_filename).stat().st_size)
        except Exception:
            length_bytes = 0
        enclosure.set("length", str(length_bytes))

        if duration_seconds and duration_seconds > 0:
            dur = ET.SubElement(item, f"{{{ITUNES_NS}}}duration")
            dur.text = str(int(duration_seconds))

        ep_img = ET.SubElement(item, f"{{{ITUNES_NS}}}image")
        ep_img.set("href", _active_cover_image_url(_date_from_episode_filename(audio_filename)))
        ET.SubElement(item, f"{{{ITUNES_NS}}}episodeType").text = "full"

        stem = Path(audio_filename).stem
        transcript_file = AUDIO_DIR / f"{stem}.txt"
        chapters_file = AUDIO_DIR / f"{stem}.chapters.json"
        if transcript_file.exists():
            transcript = ET.SubElement(item, f"{{{PODCAST_NS}}}transcript")
            transcript.set("url", safe_url_join(AUDIO_BASE_URL, transcript_file.name))
            transcript.set("type", "text/plain")
            transcript.set("language", "en")
        if chapters_file.exists():
            chapters = ET.SubElement(item, f"{{{PODCAST_NS}}}chapters")
            chapters.set("url", safe_url_join(AUDIO_BASE_URL, chapters_file.name))
            chapters.set("type", "application/json+chapters")
        return item

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")

    ET.SubElement(channel, "title").text = RSS_SETTINGS["title"]
    ET.SubElement(channel, "description").text = RSS_SETTINGS["description"]
    ET.SubElement(channel, "link").text = LISTEN_URL.rstrip("/") + "/"
    ET.SubElement(channel, "language").text = "en-us"
    ET.SubElement(channel, "lastBuildDate").text = rfc2822_now()

    atom_link = ET.SubElement(channel, f"{{{ATOM_NS}}}link")
    feed_href = (LISTEN_URL.rstrip("/") + "/feed.xml").replace("/listen/feed.xml", "/feed.xml")
    atom_link.set("href", feed_href)
    atom_link.set("rel", "self")
    atom_link.set("type", "application/rss+xml")

    ET.SubElement(channel, f"{{{ITUNES_NS}}}author").text = RSS_SETTINGS["author"]
    ET.SubElement(channel, f"{{{ITUNES_NS}}}explicit").text = "no"
    ET.SubElement(channel, f"{{{ITUNES_NS}}}type").text = "episodic"

    cat = ET.SubElement(channel, f"{{{ITUNES_NS}}}category")
    cat.set("text", RSS_SETTINGS["category"])

    img = ET.SubElement(channel, f"{{{ITUNES_NS}}}image")
    # The show identity stays fixed even during a monthly episode override.
    img.set("href", "https://aisimplify333.github.io/Daily-ai-News/assets/rss/cover_trio_master.png")

    owner = ET.SubElement(channel, f"{{{ITUNES_NS}}}owner")
    ET.SubElement(owner, f"{{{ITUNES_NS}}}name").text = RSS_SETTINGS["author"]
    ET.SubElement(owner, f"{{{ITUNES_NS}}}email").text = RSS_SETTINGS["email"]

    mp3s = sorted(AUDIO_DIR.glob("podcast_*.mp3"), key=lambda p: p.name, reverse=True)

    items_added = 0
    for mp3 in mp3s:
        if items_added >= KEEP_LAST_EPISODES:
            break
        if not is_valid_episode_filename(mp3.name):
            continue
        if not file_ok_for_feed(mp3):
            continue

        date_str = _date_from_episode_filename(mp3.name) or datetime.date.today().isoformat()
        sidecar = _load_sidecar_meta_for_date(date_str)

        title = (sidecar.get("title") or f"{RSS_SETTINGS['title']} — {date_str}").strip()
        desc = (sidecar.get("description") or f"Listen: {LISTEN_URL}").strip()

        dur = 0
        if meta.get("audio_file") == mp3.name:
            title = (meta.get("title") or title).strip()
            desc = (meta.get("show_notes") or desc).strip()
            dur = int(meta.get("duration_seconds") or 0)

        channel.append(make_item(
            title=title,
            description=desc,
            audio_filename=mp3.name,
            pubdate_rfc2822=rfc2822_from_date(date_str),
            duration_seconds=dur,
        ))
        items_added += 1

    ET.ElementTree(rss).write(FEED_XML_PATH, encoding="utf-8", xml_declaration=True)
    _safe_print(f"✅ feed.xml rebuilt from local episodes: {items_added} items")


# ----------------------------
# PRODUCER
# ----------------------------
def _maybe_append_date(title: str, date_str: str) -> str:
    if not APPEND_DATE_TO_TITLE:
        t = _smart_trim_text((title or "").strip(), EPISODE_META_MAX_TITLE)
        return t or RSS_SETTINGS['title'][:EPISODE_META_MAX_TITLE]
    t = _smart_trim_text((title or "").strip(), max(24, EPISODE_META_MAX_TITLE - len(f" — {date_str}")))
    if not t:
        return f"{RSS_SETTINGS['title']} — {date_str}"[:EPISODE_META_MAX_TITLE]
    if date_str in t:
        return t[:EPISODE_META_MAX_TITLE].strip()
    return f"{t} — {date_str}"[:EPISODE_META_MAX_TITLE].strip()


def _file_ok_min_bytes(p: Path) -> bool:
    try:
        return p.exists() and p.stat().st_size >= MIN_MP3_BYTES_FEED
    except Exception:
        return False


# ============================================================
# V3.0 AI SIGNAL ROOM — MONOLITH-SAFE FORMAT RESET
# ============================================================
# This block intentionally overrides selected v2.x creative functions while
# preserving the proven autonomous pipeline, audio assembly, feed writer,
# ElevenLabs/OpenAI fallback, and GitHub Actions workflow.

V3_SHOW_NAME = "The AI Signal Room"
V3_MODEL_VERSION_NOTE = "v3.0-ai-signal-room-format-reset"
V3_BANNED_DIALOGUE_RE = re.compile(
    r"\b(?:exactly, alex|absolutely, alex|and speaking of|speaking of|published today|published on|"
    r"that(?:'|’)s a significant risk|this is a huge leap|it(?:'|’)s happening fast|according to|"
    r"another big development|meanwhile, in|let(?:'|’)s dive in)\b",
    re.IGNORECASE,
)
V3_TEACHING_RE = re.compile(
    r"\b(?:simple version|plain english|think of it like|the part people miss|today(?:'|’)s lesson|"
    r"operator lesson|mental model|what that means|the mistake|explain|so wait|the useful way to think about it)\b",
    re.IGNORECASE,
)
V3_HUMOR_RE = re.compile(
    r"\[(?:laughs|dry laugh|scoffs|sharp exhale|under his breath|audible disbelief)\]|\b(?:come on|splendid|lovely|marvellous|nonsense|"
    r"root access|no adult supervision|confidence score|bleakest|very british|fog machine|tiny intern|lawsuit)\b",
    re.IGNORECASE,
)


def _v3_story_blob(story: Dict[str, str]) -> str:
    return " ".join([
        str(story.get("headline") or story.get("title") or ""),
        str(story.get("why_shocking") or story.get("summary") or ""),
        " ".join([str(x) for x in (story.get("data_points") or []) if str(x).strip()]),
        str(story.get("bucket") or ""),
    ]).lower()


def _episode_learning_concept(stories: List[Dict[str, str]]) -> str:
    """V3 concept selection: lead-story aligned, not generic metadata."""
    lead = stories[0] if stories else {}
    lead_blob = _v3_story_blob(lead)
    all_blob = " ".join(_v3_story_blob(s) for s in stories[:5])
    if any(k in lead_blob for k in ["diagnosis", "tumour", "tumor", "clinical", "medicine", "patient", "healthcare", "hospital"]):
        if any(k in lead_blob for k in ["99%", "accuracy", "diagnosis"]):
            return "liability chain"
        return "clinical risk transfer"
    if any(k in lead_blob for k in ["mcp", "vulnerability", "code execution", "breach", "attack surface", "security"]):
        return "agent surface area"
    if any(k in lead_blob for k in ["phone", "hardware", "device", "assistant", "agent phone"]):
        return "permission layer"
    if any(k in lead_blob for k in ["government test", "national security", "caisi", "nist", "frontier ai testing", "before launch"]):
        return "regulatory blast radius"
    if any(k in lead_blob for k in ["github", "developer", "code clone", "repo", "coding"]):
        return "developer leverage"
    if any(k in lead_blob for k in ["gpu", "chip", "compute", "data center", "datacenter", "inference"]):
        return "compute bottleneck"
    if any(k in lead_blob for k in ["model", "benchmark", "frontier", "openai", "anthropic", "deepmind", "gemini"]):
        return "model moat"
    if any(k in all_blob for k in ["healthcare", "diagnosis", "patient", "clinical"]):
        return "liability chain"
    if any(k in all_blob for k in ["agent", "workflow", "permission", "copilot"]):
        return "permission layer"
    return "leverage shift"


def _v3_concept_glossary() -> Dict[str, str]:
    return {
        "permission layer": "who can approve, access, trigger, delete, escalate, or spend when an AI agent starts acting",
        "agent surface area": "every tool, server, connector, and permission an agent can touch becomes a new place for risk",
        "clinical risk transfer": "the moment AI moves from advice into care workflow and responsibility spreads across doctors, hospitals, vendors, and patients",
        "liability chain": "the trail of accountability when an AI-shaped decision helps, harms, approves, denies, or misses something important",
        "regulatory blast radius": "how one AI model launch can pull labs, customers, regulators, and national-security teams into the same accountability zone",
        "developer leverage": "when a small tool or clone changes what builders can ship, copy, automate, or replace",
        "compute bottleneck": "the constraint created when demand for intelligence outruns chips, power, data centers, or inference economics",
        "model moat": "the advantage a lab builds when its model, data, distribution, and ecosystem make it hard to replace",
        "leverage shift": "the hidden power change underneath a headline: who gains control, who loses options, and who has to react",
    }


def _v3_concept_analogy(concept: str, top_story: Dict[str, str]) -> str:
    if concept == "liability chain":
        return "a relay race where the baton is blame; the model, vendor, institution, and human signer all touch it"
    if concept == "clinical risk transfer":
        return "moving from a helpful second opinion to a silent co-pilot in the exam room"
    if concept == "permission layer":
        return "the remote control for what an AI agent is allowed to touch, approve, buy, or break"
    if concept == "agent surface area":
        return "giving an intern keys to every room in the building and then acting surprised when a door opens"
    if concept == "regulatory blast radius":
        return "a product launch that drags the lab, the buyer, and the government into the same room before the confetti lands"
    if concept == "developer leverage":
        return "one clever repo turning into a forklift for every developer who was previously carrying boxes by hand"
    if concept == "compute bottleneck":
        return "a brilliant restaurant with one stove, a mile-long queue, and customers ordering more every minute"
    if concept == "model moat":
        return "a castle built from distribution, data, habit, and switching costs instead of stone"
    return "the quiet moment when a headline changes who has leverage before anyone admits it"


def _v3_first_nondate_data(story: Dict[str, str]) -> str:
    for dp in (story.get("data_points") or []):
        txt = str(dp).strip()
        if txt and not re.fullmatch(r"(?:published|the announcement was published|the article was published).*", txt, flags=re.IGNORECASE):
            return txt
    headline = _story_display_headline(story)
    m = re.search(r"(?:\d+%|\b\d{4}\b|\b\d{1,3}(?:,\d{3})+\b|\b\d+(?:\.\d+)?\s?(?:million|billion|trillion|stars|users|models|servers)\b)", headline, flags=re.IGNORECASE)
    return m.group(0) if m else "The provided story snippet is thin on hard numbers; the honest move is to say that and analyze consequence."


def _v3_title_candidates(stories: List[Dict[str, str]], lesson: Dict[str, object]) -> Dict[str, str]:
    top = stories[0] if stories else {}
    concept = str(lesson.get("concept") or _episode_learning_concept(stories))
    h = _story_display_headline(top)
    blob = _v3_story_blob(top)
    datum = _v3_first_nondate_data(top)
    if "99%" in datum or "99%" in h:
        spotify = "The 1% Problem Inside a 99% AI Diagnosis"
        youtube = "AI Got the Diagnosis Right. Now Who Gets Sued?"
        social = "The scary part is not the 99%. It is the one family living inside the 1%."
    elif concept == "permission layer":
        spotify = "Your AI Agent Has Keys. Who Gave It Permission?"
        youtube = "Why OpenAI Might Need a Phone to Control Your Agents"
        social = "The phone is not the product. The permission layer is."
    elif concept == "agent surface area":
        spotify = "The Hidden Attack Surface Inside AI Agents"
        youtube = "Your AI Agent Can Act. That Means It Can Break Things."
        social = "Every connector an AI agent touches becomes a new door someone has to lock."
    elif concept == "regulatory blast radius":
        spotify = "The AI Model Test Nobody Wants to Fail"
        youtube = "The Quiet Deal That Could Decide Which AI Models Go Live"
        social = "Frontier AI is entering its pre-launch inspection era."
    elif concept == "developer leverage":
        spotify = "When Developers Clone the Future Before Companies Can Sell It"
        youtube = "A Viral AI Code Clone Just Showed Where Developer Power Is Moving"
        social = "The clone is not the point. The leverage shift is."
    elif concept == "compute bottleneck":
        spotify = "The Bottleneck Behind the AI Boom"
        youtube = "The AI Race Is Becoming a Fight Over Who Can Afford the Next Answer"
        social = "The next AI winner may be the company that can afford the next answer."
    elif concept == "model moat":
        spotify = "The Model War Is Moving From Chatbots to Control"
        youtube = "Why the AI Model War Is Really a Distribution War"
        social = "The model is the headline. Control is the moat."
    else:
        core = _headline_title_core(top)
        spotify = f"Today’s AI Lesson: {concept.title()}"
        youtube = f"{core} — The Lesson Everyone Is Missing"
        social = "Most people read the AI headline. The useful part is the lesson underneath."
    return {
        "spotify_title": _smart_trim_text(_repair_episode_title(spotify, stories), EPISODE_META_MAX_TITLE),
        "youtube_title": _smart_trim_text(_repair_episode_title(youtube, stories), 96),
        "social_hook": _smart_trim_text(social, 180),
        "operator_title": f"Today’s AI Lesson: {concept.title()}",
        "archive_title": _smart_trim_text(f"{_headline_title_core(top)} — {concept.title()} Explained", 110),
    }


def build_episode_lesson_card(stories: List[Dict[str, str]]) -> Dict[str, object]:
    top = stories[0] if stories else {}
    concept = _episode_learning_concept(stories)
    glossary = _v3_concept_glossary()
    plain = glossary.get(concept, glossary["leverage shift"])
    datum = _v3_first_nondate_data(top)
    big_question = {
        "liability chain": "If the AI gets the answer right most of the time, why are we still nervous?",
        "clinical risk transfer": "When does helpful medical AI become something doctors and hospitals are accountable for?",
        "permission layer": "Is the product the agent, or the power to decide what the agent is allowed to do?",
        "agent surface area": "If an AI agent can touch more tools, does that make it more useful or more dangerous?",
        "regulatory blast radius": "Who gets to say a frontier model is safe enough before it launches?",
        "developer leverage": "When does a viral dev tool stop being a toy and start becoming leverage?",
        "compute bottleneck": "What happens when demand for AI outruns the infrastructure underneath it?",
        "model moat": "Is the best model enough, or is the real moat distribution and control?",
    }.get(concept, "What is the real power shift under today’s AI headline?")
    card: Dict[str, object] = {
        "show_name": V3_SHOW_NAME,
        "concept": concept,
        "plain_english": plain,
        "big_question": big_question,
        "simple_analogy": _v3_concept_analogy(concept, top),
        "common_misunderstanding": "People focus on the launch. The useful question is who gains control, who inherits risk, and what changes tomorrow.",
        "hard_receipt": datum,
        "listener_payoff": f"By the end, listeners should understand {concept} well enough to explain why today's AI story matters tomorrow.",
        "operator_lesson": "Do not ask only what launched. Ask what new permission, risk, cost, or accountability chain just appeared.",
        "episode_spine": _episode_spine(stories),
    }
    card["titles"] = _v3_title_candidates(stories, card)
    try:
        EPISODE_LESSON_CARD_PATH.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        LISTENER_TAKEAWAYS_PATH.write_text("\n".join([
            f"Concept: {card['concept']}",
            f"Plain English: {card['plain_english']}",
            f"Analogy: {card['simple_analogy']}",
            f"Operator lesson: {card['operator_lesson']}",
        ]) + "\n", encoding="utf-8")
    except Exception:
        pass
    return card


def build_episode_learning_promise(stories: List[Dict[str, str]]) -> Dict[str, object]:
    card = build_episode_lesson_card(stories)
    promise = {
        "concept": card["concept"],
        "plain_english": card["plain_english"],
        "listener_promise": card["listener_payoff"],
        "operator_lesson": card["operator_lesson"],
        "episode_spine": card["episode_spine"],
        "big_question": card["big_question"],
        "simple_analogy": card["simple_analogy"],
        "hard_receipt": card["hard_receipt"],
        "teaching_moves_required": [
            "Alex asks The Question Nobody Wants to Ask",
            "Jamie delivers Jamie’s Simple Version in plain English",
            "Rufus Ruins the Press Release with a receipt and dry undercut",
            "The hosts play Signal or Static",
            "The Ledger Readout turns the lesson into tomorrow’s operator decision",
        ],
    }
    try:
        LEARNING_PROMISE_PATH.write_text(json.dumps(promise, indent=2, ensure_ascii=False), encoding="utf-8")
        (BASE_DIR / "episode_learning_promise.txt").write_text(
            f"Today’s AI Lesson: {promise['concept']}\n{promise['plain_english']}\nOperator lesson: {promise['operator_lesson']}\n",
            encoding="utf-8",
        )
    except Exception:
        pass
    return promise


def _learning_promise_prompt(stories: List[Dict[str, str]]) -> str:
    card = build_episode_lesson_card(stories)
    return (
        "TODAY'S AI LESSON — THIS IS THE PRODUCT PROMISE:\n"
        f"- Named concept: {card['concept']}\n"
        f"- Plain English: {card['plain_english']}\n"
        f"- Big question: {card['big_question']}\n"
        f"- Analogy that must land naturally: {card['simple_analogy']}\n"
        f"- Hard receipt to use honestly: {card['hard_receipt']}\n"
        f"- Operator lesson: {card['operator_lesson']}\n"
        "Teach through conversation, not lecture. Alex gets curious, Jamie makes it clear, Rufus makes it memorable.\n"
    )


def _episode_spine(stories: List[Dict[str, str]]) -> str:
    concept = _episode_learning_concept(stories)
    top = stories[0] if stories else {}
    headline = _story_display_headline(top) or "today's AI shift"
    if concept == "liability chain":
        return f"{headline} is not just a breakthrough story; it is a liability-chain story about who owns the mistake."
    if concept == "clinical risk transfer":
        return f"{headline} shows AI moving from helpful advice into accountable care workflow."
    if concept == "permission layer":
        return f"{headline} is really about who controls what agents are allowed to do."
    if concept == "agent surface area":
        return f"{headline} shows that every new agent connector also creates a new place for risk."
    if concept == "regulatory blast radius":
        return f"{headline} shows frontier AI entering its inspection era before the launch button gets pressed."
    if concept == "developer leverage":
        return f"{headline} is a developer-leverage story: who can build, copy, and ship faster than the market can price in."
    return "Today’s stories are not five separate headlines; they are evidence of one AI leverage shift."


def build_signal_or_static_game(stories: List[Dict[str, str]]) -> Dict[str, object]:
    card = build_episode_lesson_card(stories)
    candidates = []
    for i, s in enumerate(stories[:3], start=1):
        h = _story_display_headline(s)
        if not h:
            continue
        candidates.append({
            "rank": i,
            "story": h,
            "question": f"Signal or Static: is this a real {card['concept']} shift, or just headline noise?",
            "jamie_angle": "Signal if it changes what real people or teams must do tomorrow; static if it is only launch theater.",
            "rufus_angle": "Follow the liability, money, or permission trail. That is where the signal hides.",
        })
    game = {"segment_name": "Signal or Static", "rules": "Each host must make a fast call: SIGNAL, STATIC, or TOO EARLY.", "items": candidates}
    try:
        SIGNAL_OR_STATIC_PATH.write_text(json.dumps(game, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return game


def build_scene_cards(stories: List[Dict[str, str]]) -> Dict[str, object]:
    card = build_episode_lesson_card(stories)
    game = build_signal_or_static_game(stories)
    top = stories[0] if stories else {}
    cards = [
        {"scene": "Cold Open: The Question Nobody Wants to Ask", "owner": "ALEX", "purpose": "open with curiosity, not summary", "must_include": [card["big_question"], "one quick Jamie correction", "one Rufus dry undercut", "[MUSIC]"]},
        {"scene": "Today's AI Lesson", "owner": "JAMIE", "purpose": "promise the concept and payoff", "must_include": [card["concept"], card["plain_english"], "why listeners will be smarter by the end"]},
        {"scene": "The Spark", "owner": "ALEX", "purpose": "use the lead story to introduce the lesson", "must_include": [_story_display_headline(top), card["hard_receipt"], "why the headline is not the real story"]},
        {"scene": "Jamie’s Simple Version", "owner": "JAMIE", "purpose": "plain-English teaching through analogy", "must_include": [card["simple_analogy"], "human/operator consequence", "Alex pushback"]},
        {"scene": "Rufus Ruins the Press Release", "owner": "RUFUS", "purpose": "dry wit plus receipt, money, liability, or incentive", "must_include": ["one dry British undercut", "one receipt", "one skeptical prediction"]},
        {"scene": "Signal or Static", "owner": "ALL", "purpose": "interactive game so the audience can play along", "must_include": ["SIGNAL / STATIC / TOO EARLY calls", "fast disagreement", "one laugh"]},
        {"scene": "The Proof Stack", "owner": "ALL", "purpose": "supporting stories prove or complicate the lesson", "must_include": ["2-3 supporting stories", "one contradiction", "one operator takeaway"]},
        {"scene": "The Ledger Readout", "owner": "ROTATING", "purpose": "sponsor as operator payoff, spoken as The Ledger", "must_include": ["what changed", "who wins", "who is exposed", f"{THELEDGR_SPOKEN_URL}"]},
        {"scene": "Final Button", "owner": "ALEX/RUFUS", "purpose": "end with one unresolved question for tomorrow", "must_include": ["one sticky line", "tomorrow curiosity", "no tidy wrap"]},
    ]
    payload = {"show": V3_SHOW_NAME, "lesson": card, "signal_or_static": game, "cards": cards}
    try:
        SCENE_CARDS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return payload


def _scene_cards_prompt(stories: List[Dict[str, str]], seg_num: int) -> str:
    payload = build_scene_cards(stories)
    cards = payload["cards"]
    if seg_num == 1:
        use = cards[:3]
    elif seg_num == 2:
        use = [cards[3]]
    elif seg_num == 3:
        use = [cards[4]]
    elif seg_num == 4:
        use = [cards[5], cards[6]]
    else:
        use = [cards[7], cards[8]]
    return "V3.0 SCENE CARDS FOR THIS SEGMENT:\n" + json.dumps(use, indent=2, ensure_ascii=False)


def build_forwardable_targets(stories: List[Dict[str, str]]) -> List[Dict[str, str]]:
    card = build_episode_lesson_card(stories)
    concept = str(card.get("concept"))
    targets = [
        {"type": "alex_pressure_question", "speaker": "ALEX", "target": str(card.get("big_question"))},
        {"type": "jamie_simple_version", "speaker": "JAMIE", "target": f"The simple version is this: {card.get('plain_english')}."},
        {"type": "jamie_human_line", "speaker": "JAMIE", "target": "The scary part is not the average result. It is the person, patient, team, or company living inside the exception."},
        {"type": "rufus_undercut", "speaker": "RUFUS", "target": "Lovely. We have automated the decision and preserved the blame. Very efficient, in the bleakest possible sense."},
        {"type": "analogy_line", "speaker": "JAMIE", "target": f"Think of it like {card.get('simple_analogy')}."},
        {"type": "operator_lesson", "speaker": "ALEX", "target": str(card.get("operator_lesson"))},
        {"type": "final_button", "speaker": "RUFUS", "target": f"The question for tomorrow is not whether {concept} sounds clever. It is who gets caught when it becomes real."},
    ]
    try:
        FORWARDABLE_TARGETS_PATH.write_text(json.dumps(targets, indent=2, ensure_ascii=False), encoding="utf-8")
        FORWARDABLE_LINE_TARGETS_PATH.write_text(json.dumps({"minimum_required": 5, "targets": targets}, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return targets


def _forwardable_targets_prompt(stories: List[Dict[str, str]]) -> str:
    targets = build_forwardable_targets(stories)
    lines = ["V3.0 MUST-LAND MOMENTS — write these as natural dialogue, not as bullets:"]
    for t in targets:
        lines.append(f"- {t['speaker']} / {t['type']}: {t['target']}")
    lines.append("At least three must appear almost verbatim, and at least one must be funny or dry.")
    return "\n".join(lines)


def _strict_dialogue_rules() -> str:
    return (
        "V3.0 AI SIGNAL ROOM RULES — NON-NEGOTIABLE:\n"
        "- Output dialogue only with EXACT labels: ALEX:, JAMIE:, RUFUS:. Segment markers ### and [MUSIC] are allowed and not spoken.\n"
        "- This is NOT a news digest. It is one AI lesson taught through dynamic scenes, jokes, receipts, and payoff.\n"
        "- No monologues: normal host turns should be 6-32 words. Hard maximum is 45 words unless a repair is impossible.\n"
        "- Every scene must move: Alex asks/challenges → Jamie explains/pushes back → Rufus undercuts/brings receipt → Jamie reframes → Alex lands the lesson.\n"
        "- Use the recurring rituals by name where natural: The Question Nobody Wants to Ask, Jamie’s Simple Version, Rufus Ruins the Press Release, Signal or Static, The Ledger Readout, Final Button.\n"
        "- Teach like a smart friend: one plain-English explanation, one analogy, one receipt, one practical lesson.\n"
        "- Humor is required but must reveal the stakes. Dry wit, quick teasing, and smart undercuts only. No goofy filler.\n"
        "- Ban filler phrases: Exactly, Alex; Absolutely; And speaking of; Published today; That’s a significant risk; This is a huge leap; It’s happening fast; According to.\n"
        "- The sponsor is spoken ONLY as 'The Ledger'. Never say TheLEDGR as a spoken word. The URL is T-H-E-L-E-D-G-R dot I-O.\n"
        "- Every segment must include friction: a challenge, correction, interruption, or playful disagreement.\n"
        "- Every segment must include one line strong enough that a listener would quote it.\n"
    )


def _segment_assignment(seg_num: int) -> str:
    if seg_num == 1:
        return (
            "ACT 1 — Cold Open + Today’s AI Lesson. Start with The Question Nobody Wants to Ask, not a headline. "
            "Alex asks the listener’s real question; Jamie gives a quick correction; Rufus lands a dry undercut; then [MUSIC]. "
            "After [MUSIC], Alex delivers a short native sponsor line for The Ledger and promises the one AI concept listeners will understand by the end."
        )
    if seg_num == 2:
        return (
            "ACT 2 — Jamie’s Simple Version. All three hosts may participate. Alex keeps asking the obvious questions. "
            "Jamie explains the concept in plain English with an analogy, then makes the human/operator stakes feel real. "
            "This should feel like smart educational banter, not a lecture."
        )
    if seg_num == 3:
        return (
            "ACT 3 — Rufus Ruins the Press Release. Alex brings in Rufus to separate signal from corporate theater. "
            "Rufus must bring one receipt, one incentive/liability read, one dry British undercut, and one skeptical prediction. "
            "Jamie challenges him once so it does not become a monologue."
        )
    if seg_num == 4:
        return (
            "ACT 4 — Signal or Static + Proof Stack. All three hosts play Signal or Static on the supporting stories. "
            "The point is interactivity: real shift, hype, or too early? Let them disagree briefly, laugh once, then pull the pattern together."
        )
    return (
        "ACT 5 — The Ledger Readout + Final Button. Turn the lesson into operator value: what changed, who wins, who is exposed, what to watch tomorrow. "
        "End with a sticky unresolved question, not a tidy summary. The final line should make tomorrow’s episode feel necessary."
    )


def _segment_prompt(seg_num: int, seg_words_min: int, seg_words_target: int, date_str: str,
                    stories: List[Dict[str, str]], sponsors: List[Dict[str, str]]) -> str:
    extra = ""
    if seg_num in (1, 2, 3, 4):
        extra += (
            "- DO NOT sign off. Keep curiosity open.\n"
            "- No monologues. No generic headline relay. No stale conference-panel phrasing.\n"
            "- Every 4-7 turns must contain a challenge, correction, joke, or reframe.\n"
        )
    if seg_num == 1:
        extra += (
            "- Include [MUSIC] after the cold open.\n"
            "- After [MUSIC], Alex must say 'The Ledger' and the URL exactly as T-H-E-L-E-D-G-R dot I-O.\n"
            "- Do not say TheLEDGR in spoken dialogue.\n"
        )
    if seg_num == 2:
        extra += "- ALEX, JAMIE and RUFUS may speak. This is the clearest educational scene of the episode.\n"
    if seg_num == 3:
        extra += "- Rufus must not lecture. He should be surgical, dry, and interrupted at least once.\n"
    if seg_num == 4:
        extra += "- Play Signal or Static explicitly. Use SIGNAL, STATIC, or TOO EARLY as quick calls.\n"
    if seg_num == 5:
        extra += "- Include The Ledger Readout and Final Button. End unresolved.\n"

    story_block = _story_block(stories)
    return f"""
You are writing {V3_SHOW_NAME}, presented by TheLEDGR, for {date_str}.
This is ONLY {_segment_header(seg_num)}.

PERSONAS:
- ALEX: curious driver, pressure-question host, listener avatar. He challenges jargon and asks what everyone is thinking.
- JAMIE: smart translator. Warm, sharp, plain-English, emotionally alive. She turns complexity into something useful.
- RUFUS: British receipt goblin. Dry wit, finance/regulation/liability lens, compact and memorable.

{_strict_dialogue_rules()}

SEGMENT REQUIREMENTS:
- The FIRST line MUST be exactly: "{_segment_header(seg_num)}"
- Suggested segment length is {seg_words_min} words and target around {seg_words_target} words.
- Keep most spoken turns under 45 words.
- Every story must become a scene, not a paragraph.
- Every segment must teach, make us smile, use one receipt, and land one takeaway.

EPISODE SPINE:
{_episode_spine(stories)}

{_learning_promise_prompt(stories)}

WHAT THIS SEGMENT MUST DO:
{_segment_assignment(seg_num)}

{_scene_cards_prompt(stories, seg_num)}

SIGNAL OR STATIC GAME:
{json.dumps(build_signal_or_static_game(stories), indent=2, ensure_ascii=False)}

FORWARDABLE LINE TARGETS:
{_forwardable_targets_prompt(stories)}

SPECIAL INSTRUCTIONS:
{extra}

TODAY'S STORIES:
{story_block}

NOW OUTPUT ONLY THIS SEGMENT.
""".strip()


def _segment_validate(seg_text: str, seg_num: int, seg_words_min: int, seg_words_max: int) -> List[str]:
    issues: List[str] = []
    if not seg_text.strip().startswith(_segment_header(seg_num)):
        issues.append(f"Segment {seg_num} missing required first line '{_segment_header(seg_num)}'.")
    for ln in seg_text.splitlines():
        line = ln.strip()
        if not line:
            continue
        if line.startswith("###") or line.upper() == "[MUSIC]":
            continue
        if not SPEAKER_RE.match(line):
            issues.append("Found non-labeled spoken line(s).")
            break
    wc = _word_count(seg_text)
    # Word-count bands are advisory, never validation failures.
    if seg_num == 1 and "[MUSIC]" not in seg_text:
        issues.append("Segment 1 missing [MUSIC] marker after cold open.")
    if seg_num < 5 and EARLY_SIGNOFF_RE.search(seg_text or ""):
        issues.append(f"Segment {seg_num} contains premature sign-off language.")
    counts = _speaker_line_counts(seg_text)
    if counts.get("ALEX", 0) < 4:
        issues.append("Alex is not active enough; he must drive curiosity.")
    if seg_num == 2 and min(counts.get("ALEX", 0), counts.get("JAMIE", 0)) < 6:
        issues.append("Segment 2 needs more Alex/Jamie back-and-forth.")
    if seg_num == 3 and counts.get("RUFUS", 0) < 6:
        issues.append("Segment 3 needs more Rufus receipt/undercut lines.")
    if seg_num in (4, 5) and min(counts.get("ALEX", 0), counts.get("JAMIE", 0), counts.get("RUFUS", 0)) < 3:
        issues.append("All three hosts must be active in this segment.")
    if _max_consecutive_speaker_lines(seg_text) > 2:
        issues.append("Too monologue-heavy: more than two consecutive lines from one speaker.")
    if V3_BANNED_DIALOGUE_RE.search(seg_text or ""):
        issues.append("Banned filler phrase detected. Replace with dynamic scene dialogue.")
    if _cue_count(seg_text, INTERRUPTION_CUE_RE) < 1 and not re.search(r"\b(wait|hold on|come on|no,|but|so you(?:'|’)re telling me)\b", seg_text, flags=re.IGNORECASE):
        issues.append("Not enough interruption, challenge, or correction.")
    if _cue_count(seg_text, REACTION_CUE_RE) < 1 and not V3_HUMOR_RE.search(seg_text or ""):
        issues.append("Not enough audible realism or humor beat.")
    if not V3_TEACHING_RE.search(seg_text or ""):
        issues.append("Missing plain-English teaching beat.")
    if seg_num == 4 and not re.search(r"\b(signal|static|too early)\b", seg_text, flags=re.IGNORECASE):
        issues.append("Segment 4 must explicitly play Signal or Static.")
    if seg_num == 5 and "the ledger" not in (seg_text or "").lower():
        issues.append("Segment 5 needs The Ledger Readout.")
    return issues


def _script_has_learning_arc(script: str, stories: List[Dict[str, str]]) -> bool:
    low = (script or "").lower()
    concept = _episode_learning_concept(stories).lower()
    return concept in low and bool(V3_TEACHING_RE.search(low)) and ("signal or static" in low or "the ledger readout" in low)


def _script_has_scene_shape(script: str) -> bool:
    low = (script or "").lower()
    rituals = ["question nobody wants to ask", "jamie", "simple version", "rufus", "press release", "signal or static", "the ledger readout"]
    return sum(1 for r in rituals if r in low) >= 4


def _script_summary_heavy_ratio(script: str) -> float:
    lines = [ln for ln in (script or "").splitlines() if SPEAKER_RE.match(ln.strip())]
    if not lines:
        return 1.0
    bad = 0
    for ln in lines:
        if V3_BANNED_DIALOGUE_RE.search(ln) or re.search(r"\b(published|according to|the article|the report|another development)\b", ln, flags=re.IGNORECASE):
            bad += 1
    return bad / max(1, len(lines))


def _title_matches_story(title: str, stories: List[Dict[str, str]]) -> bool:
    if not title or not stories:
        return False
    lead = stories[0]
    title_low = title.lower()
    lead_blob = _v3_story_blob(lead)
    concept = _episode_learning_concept(stories).lower()
    if concept in title_low:
        return True
    title_tokens = {t for t in normalize_text(title).split() if len(t) >= 4}
    lead_tokens = {t for t in normalize_text(_story_display_headline(lead)).split() if len(t) >= 4}
    if len(title_tokens & lead_tokens) >= 2:
        return True
    if "diagnosis" in lead_blob and any(k in title_low for k in ["diagnosis", "liability", "sued", "99%", "1%"]):
        return True
    if "phone" in lead_blob and any(k in title_low for k in ["phone", "permission", "agent"]):
        return True
    if "security" in lead_blob and any(k in title_low for k in ["security", "attack", "surface"]):
        return True
    return False


def _spoken_script_has_bad_brand(script: str) -> bool:
    # Written metadata can say TheLEDGR; spoken dialogue should not.
    for ln in (script or "").splitlines():
        if SPEAKER_RE.match(ln.strip()) and "TheLEDGR" in ln:
            return True
    return False


def _podcast_native_title(stories: List[Dict[str, str]], title_style: str, date_str: str) -> str:
    lesson = build_episode_lesson_card(stories)
    title = str((lesson.get("titles") or {}).get("spotify_title") or "")
    if not title:
        title = f"Today’s AI Lesson: {str(lesson.get('concept') or 'The Power Shift')}"
    return _smart_trim_text(_repair_episode_title(title, stories), max(42, EPISODE_META_MAX_TITLE - (len(f" — {date_str}") if APPEND_DATE_TO_TITLE else 0)))


def _make_show_notes_hook(top_story: Dict[str, str]) -> str:
    # Requires access to full story set for best result; this fallback stays accurate to the lead.
    h = _headline_title_core(top_story)
    blob = _v3_story_blob(top_story)
    if "diagnosis" in blob or "tumour" in blob or "tumor" in blob:
        hook = f"{h}. The useful lesson is the liability chain behind healthcare AI: who owns the mistake when software shapes care?"
    elif "phone" in blob:
        hook = f"{h}. The useful lesson is the permission layer: the device matters less than what the agent can control."
    elif "security" in blob or "vulnerability" in blob:
        hook = f"{h}. The useful lesson is agent surface area: every new connector is a new place for risk."
    else:
        hook = f"{h}. The useful lesson is who gains leverage and who has to react tomorrow."
    return _smart_trim_text(hook, 300)


def _marketing_hook_from_stories(stories: List[Dict[str, str]]) -> str:
    card = build_episode_lesson_card(stories)
    social = str((card.get("titles") or {}).get("social_hook") or "").strip()
    return _smart_trim_text(social or f"Today’s AI lesson: {card.get('concept')}", 180)


def generate_marketing_pack(
    stories: List[Dict[str, str]],
    date_str: str,
    listen_url: str,
    tracking: Optional[Dict[str, str]] = None,
    experiments: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    tracking = tracking or {}
    experiments = experiments or {}
    ordered = order_stories_for_episode(stories[:5])
    top_story = ordered[0] if ordered else {}
    card = build_episode_lesson_card(ordered)
    titles = card.get("titles") or {}
    spotify_title = str(titles.get("spotify_title") or _podcast_native_title(ordered, "lesson", date_str))
    youtube_title = str(titles.get("youtube_title") or spotify_title)
    hook = _smart_trim_text(str(titles.get("social_hook") or _marketing_hook_from_stories(ordered)), 180)
    subscribe_url = PUBLIC_SUBSCRIBE_URL
    listen_cta = tracking.get("listen", listen_url)
    hashtags = _hashtags_from_stories(ordered, max_tags=8)
    story_bullets = "\n".join([f"• {_story_display_headline(s)}" for s in ordered[:5] if _story_display_headline(s)])
    keywords = _v3_seo_keywords(ordered, card)
    show_notes_hook = (
        f"{hook} Today in {V3_SHOW_NAME}, Alex, Jamie, and Rufus teach {card['concept']}: {card['plain_english']}."
    )
    cta_line = f"For the operator version of the lesson, subscribe to TheLEDGR: {subscribe_url}"
    return {
        "hook": hook,
        "tweet1": f"Today’s AI lesson: {card['concept']}\n\n{hook}\n\nListen: {listen_cta}",
        "tweet2": f"The headline tells you what happened. The Ledger tells you what it changes.\n\n{cta_line}\n\n{hashtags}",
        "yt_title": spotify_title,
        "youtube_title": youtube_title,
        "spotify_title": spotify_title,
        "yt_description": (f"{show_notes_hook}\n\nWhat we covered:\n{story_bullets}\n\nListener takeaway: {card['operator_lesson']}\n\nKeywords: {keywords}\n\n{cta_line}")[:1400],
        "show_notes": (f"{show_notes_hook}\n\nWhat we covered:\n{story_bullets}\n\nToday’s AI Lesson: {card['concept']}\nPlain English: {card['plain_english']}\nAnalogy: {card['simple_analogy']}\n\nFinal Button: {build_final_button(ordered)}\n\n{cta_line}"),
        "show_notes_hook": show_notes_hook,
        "episode_blurb": f"A dynamic AI lesson through the day’s biggest stories: {card['concept']}, explained with banter, receipts, Signal or Static, and The Ledger Readout.",
        "tomorrow_tease": build_final_button(ordered),
        "seo_keywords": keywords,
        "hashtags": hashtags,
    }


def _v3_seo_keywords(stories: List[Dict[str, str]], card: Dict[str, object]) -> str:
    terms = ["AI news", "artificial intelligence", "The AI Signal Room", str(card.get("concept") or "AI strategy")]
    for s in stories[:5]:
        terms.append(_normalize_vertical_bucket(s.get("bucket", "")).replace("_", " "))
        for ent in (s.get("key_entities") or [])[:4]:
            ent_s = str(ent).strip()
            if ent_s and "Google News" not in ent_s:
                terms.append(ent_s)
    seen: List[str] = []
    for t in terms:
        t = re.sub(r"\s+", " ", t).strip()
        if t and t.lower() not in [x.lower() for x in seen]:
            seen.append(t)
    return ", ".join(seen[:18])


def build_final_button(stories: List[Dict[str, str]]) -> str:
    card = build_episode_lesson_card(stories)
    concept = str(card.get("concept") or "AI leverage")
    if concept == "liability chain":
        line = "Tomorrow’s question: when AI gets almost everything right, who is ready to own the one thing it gets wrong?"
    elif concept == "permission layer":
        line = "Tomorrow’s question: if your agent can act for you, who decided where its authority stops?"
    elif concept == "agent surface area":
        line = "Tomorrow’s question: which new AI connector quietly became the door nobody remembered to lock?"
    else:
        line = f"Tomorrow’s question: who understands the {concept} before it shows up in their budget, product, or job?"
    try:
        FINAL_BUTTON_PATH.write_text(line + "\n", encoding="utf-8")
    except Exception:
        pass
    return line


def build_episode_aircheck(script: str, stories: List[Dict[str, str]], pack: Dict[str, str], sponsors: List[Dict[str, str]], date_str: str) -> Dict[str, object]:
    title = pack.get("spotify_title") or pack.get("yt_title") or ""
    desc = pack.get("show_notes_hook") or pack.get("yt_description") or ""
    moments = extract_forwardable_moments(script, stories=stories, max_items=8)
    sponsor = build_sponsor_delivery_report(script, stories, date_str)
    clean_stories = _dedupe_story_families([_coerce_story_record(dict(s)) for s in stories if _story_display_headline(s)])
    buckets = {_normalize_vertical_bucket(s.get("bucket", "")) for s in clean_stories}
    lead_heat = _ai_heat_score(clean_stories[0]) if clean_stories else 0.0
    receipt_scores = [_receipt_quality_score(s) for s in clean_stories[:5]]
    duplicate_family_risk = len(clean_stories) < len([s for s in stories if _story_display_headline(s)])
    blank_story_slot = len(clean_stories) < min(5, len(stories)) or any(not _story_display_headline(s) for s in stories[:5])
    targets = build_forwardable_exchange_map(script, clean_stories)
    target_hits = sum(1 for m in targets.get("matches", []) if m.get("forwardable"))
    summary_ratio = _script_summary_heavy_ratio(script)
    checks = {
        "lead_story_heat": lead_heat >= 42.0 or (_receipt_quality_score(clean_stories[0]) if clean_stories else 0) >= 7,
        "lead_receipts": bool(receipt_scores and receipt_scores[0] >= 3),
        "story_variety": len(buckets) >= 3,
        "no_duplicate_story_family": not duplicate_family_risk,
        "no_blank_story_slots": not blank_story_slot,
        "title_quality": bool(title and not BAD_TITLE_FRAGMENT_RE.search(title) and len(title) >= 32 and _title_matches_story(title, clean_stories)),
        "description_quality": bool(desc and not BAD_MARKETING_OPENERS_RE.search(desc) and not BAD_TITLE_FRAGMENT_RE.search(desc) and len(desc) >= 120),
        "sponsor_quality": sponsor.get("TheLEDGR_Readout_present") and sponsor.get("spoken_url_present") and sponsor.get("brand_present") and not _spoken_script_has_bad_brand(script),
        "forwardable_moments": len(moments) >= FORWARDABLE_MIN_PER_EPISODE and target_hits >= 3,
        "learning_arc": _script_has_learning_arc(script, clean_stories),
        "scene_shape": _script_has_scene_shape(script),
        "signal_or_static": "signal or static" in (script or "").lower(),
        "real_humor_or_banter": bool(V3_HUMOR_RE.search(script or "")),
        "no_monologue": _max_consecutive_speaker_lines(script) <= 2 and _long_spoken_line_count(script, 55) <= 4,
        "not_summary_heavy": summary_ratio <= 0.10,
        "malformed_metadata": not (BAD_TITLE_FRAGMENT_RE.search(title or "") or BAD_MARKETING_OPENERS_RE.search(desc or "")),
    }
    score = round(100.0 * sum(1 for v in checks.values() if v) / max(1, len(checks)), 1)
    caps: List[float] = []
    if not checks["learning_arc"]:
        caps.append(72.0)
    if not checks["scene_shape"]:
        caps.append(74.0)
    if not checks["real_humor_or_banter"]:
        caps.append(76.0)
    if not checks["forwardable_moments"]:
        caps.append(74.0)
    if not checks["title_quality"]:
        caps.append(70.0)
    if not checks["sponsor_quality"]:
        caps.append(70.0)
    if not checks["not_summary_heavy"]:
        caps.append(68.0)
    if not checks["lead_receipts"]:
        caps.append(72.0)
    if not checks["no_duplicate_story_family"]:
        caps.append(68.0)
    if not checks["no_blank_story_slots"]:
        caps.append(64.0)
    if min(receipt_scores or [0]) < 2:
        caps.append(76.0)
    if caps:
        score = round(min(score, min(caps)), 1)
    result = {
        "date": date_str,
        "show": V3_SHOW_NAME,
        "score": score,
        "target_band": "88-95",
        "pass": score >= 84.0,
        "checks": checks,
        "lead_heat": lead_heat,
        "receipt_scores": receipt_scores,
        "summary_heavy_ratio": round(summary_ratio, 3),
        "duplicate_family_risk": duplicate_family_risk,
        "blank_story_slot": blank_story_slot,
        "forwardable_count": len(moments),
        "forwardable_target_hits": target_hits,
        "sponsor": sponsor,
        "lesson_card": build_episode_lesson_card(clean_stories),
        "title": title,
        "description_first_180": (desc or "")[:180],
        "note": "V3.0 brutal aircheck. No fake 90s: missing moments, scene shape, humor, sponsor pronunciation, or title/story alignment hard-cap the score before TTS/audio.",
    }
    try:
        SCRIPT_AIRCHECK_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return result


def _append_teaching_arc_fallback_if_needed(script: str, stories: List[Dict[str, str]], date_str: str) -> str:
    """V3 deterministic rescue: adds a real lesson/game/readout spine before audio if the model missed it."""
    card = build_episode_lesson_card(stories)
    lines = script.splitlines() if script else []
    low = (script or "").lower()
    inserts: List[str] = []
    if not _script_has_learning_arc(script, stories):
        inserts.extend([
            "ALEX: Wait — give me the useful version. What is today’s AI lesson?",
            f"JAMIE: The simple version is {card['concept']}. In plain English, {card['plain_english']}.",
            f"JAMIE: Think of it like {card['simple_analogy']}.",
            "RUFUS: [dry laugh] Which is usually where the press release ends and the invoice, lawsuit, or audit begins.",
            f"ALEX: So the operator lesson is this: {card['operator_lesson']}",
        ])
    if "signal or static" not in low:
        inserts.extend([
            "ALEX: Quick round — Signal or Static? Real shift, hype, or too early?",
            "JAMIE: Signal if it changes what a team has to do tomorrow. Static if it is only launch theater.",
            "RUFUS: Too early when the demo is shiny and the accountability is conveniently missing. A beloved genre.",
        ])
    if inserts:
        # Insert near Segment 4 if possible; otherwise append before close.
        idx = next((i for i, ln in enumerate(lines) if re.match(r"^###\s*SEGMENT\s*4\b", ln.strip(), flags=re.IGNORECASE)), None)
        if idx is None:
            idx = max(0, len(lines) - 6)
        lines[idx + 1:idx + 1] = inserts
        script = "\n".join(lines).strip()
    return script


def produce_episode() -> None:
    from production_calendar import assert_production_allowed
    assert_production_allowed(production_date())
    if not _has_ffmpeg():
        raise RuntimeError("ffmpeg is required for stitching and mastering. Install it on runner/host.")
    ensure_audio_brandkit()
    intro_asset = _resolve_audio_asset(INTRO_PATH, BRANDKIT_SFX_DIR / "intro_sting_brand.mp3")
    outro_asset = _resolve_audio_asset(OUTRO_PATH, BRANDKIT_SFX_DIR / "outro_theme_brand.mp3")
    transition_asset = _resolve_audio_asset(TRANSITION_PATH, BRANDKIT_SFX_DIR / "segment_transition_brand.mp3")
    _require_intro_outro_if_needed(intro_asset=intro_asset, outro_asset=outro_asset, transition_asset=transition_asset)

    today = production_date()
    final_mp3 = AUDIO_DIR / f"podcast_{today}.mp3"

    if final_mp3.exists() and _file_ok_min_bytes(final_mp3) and not FORCE_REBUILD:
        _safe_print(f"🛑 Today's episode already exists ({final_mp3.name}). Set FORCE_REBUILD=true to regenerate.")
        try:
            final_audio = AudioSegment.from_mp3(final_mp3)
            duration_seconds = int(len(final_audio) / 1000)
        except Exception:
            duration_seconds = 0

        sidecar = _load_sidecar_meta_for_date(today)
        meta = {
            "date": today,
            "title": sidecar.get("title") or f"{RSS_SETTINGS['title']} — {today}",
            "listen_url": LISTEN_URL,
            "minutes": round(duration_seconds / 60.0, 2) if duration_seconds else 0,
            "audio_file": final_mp3.name,
            "audio_url": AUDIO_BASE_URL + final_mp3.name,
            "duration_seconds": duration_seconds,
            "show_notes": sidecar.get("description") or f"LISTEN: {LISTEN_URL}",
        }
        update_feed_xml(meta)
        return

    _safe_print(" >> 📰 GATHERING INTEL (RSS PRIMARY)...")
    intel = broaden_intel_pool()
    if not intel:
        _safe_print("    ⚠️ RSS empty. Grounded search must supply verified stories.")

    candidate_debug = select_story_candidates(intel, n=40, memory=load_show_memory(), bucket_cap=STORY_BUCKET_CAP)
    STORY_SCORES_PATH.write_text(
        json.dumps(build_story_debug_table(candidate_debug), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    experiments = choose_episode_experiments(seed=today)
    sponsors = apply_sponsor_variant(load_sponsors(), experiments=experiments, spoken_url=THELEDGR_SPOKEN_URL)
    stories = order_stories_for_episode(pick_top_stories(intel, n=5))
    if len(stories) < 3:
        _safe_print(f"    ⚠️ Story slate thin after selection ({len(stories)}). Broadening and retrying...")
        intel = broaden_intel_pool()
        candidate_debug = select_story_candidates(intel, n=60, memory=load_show_memory(), bucket_cap=STORY_BUCKET_CAP)
        STORY_SCORES_PATH.write_text(json.dumps(build_story_debug_table(candidate_debug), indent=2, ensure_ascii=False), encoding="utf-8")
        stories = order_stories_for_episode(pick_top_stories(intel, n=5))
    if len(stories) < 3:
        raise RuntimeError(f"Unable to build the required 3-story slate. Only {len(stories)} stories survived intake + selection.")

    _safe_print(" >> ✍️ WRITING FULL EPISODE (5 segments)...")
    script = generate_episode_script(stories, sponsors, today)
    script = enforce_episode_numeric_density(script, stories, today)
    script = enforce_temporal_consistency(script, today)
    script = ensure_sponsor_delivery(script, sponsors)
    script = ensure_theledgr_readout(script, stories, today)
    script = _append_forwardable_fallbacks_if_needed(script, stories)
    script = _append_teaching_arc_fallback_if_needed(script, stories, today)
    script = _strip_premature_signoffs(_sanitize_dialogue_only(script))

    issues = validate_script(script, stories=stories)
    if issues:
        raise RuntimeError("Script validation failed:\n" + "\n".join(issues))

    pre_tracking = build_episode_tracking_payload(
        date_str=today,
        episode_title=stories[0].get("headline", RSS_SETTINGS["title"]),
        listen_url=LISTEN_URL,
        subscribe_url=THELEDGR_SUBSCRIBE_URL,
        experiments=experiments,
    )
    pre_pack = generate_marketing_pack(stories, today, LISTEN_URL, tracking=pre_tracking, experiments=experiments)
    aircheck = build_episode_aircheck(script, stories, pre_pack, sponsors, today)
    EPISODE_AIRCHECK_PATH.write_text(json.dumps(aircheck, indent=2, ensure_ascii=False), encoding="utf-8")
    SPONSOR_DELIVERY_REPORT_PATH.write_text(json.dumps(build_sponsor_delivery_report(script, stories, today), indent=2, ensure_ascii=False), encoding="utf-8")
    FORWARDABLE_EXCHANGE_MAP_PATH.write_text(json.dumps(build_forwardable_exchange_map(script, stories), indent=2, ensure_ascii=False), encoding="utf-8")
    if not aircheck.get("pass"):
        _safe_print(f"    ⚠️ Pre-TTS aircheck score {aircheck.get('score')} — continuing after deterministic text repairs; inspect episode_aircheck.json.")

    if SAVE_SCRIPT:
        script_path = BASE_DIR / f"script_{today}.txt"
        script_path.write_text(script, encoding="utf-8")
        _safe_print(f"    ✅ Saved script: {script_path.name}")

    from production_standards import require_script
    require_script(script, today)
    from jamie_transformation import prepare_cue
    from production_resilience import feature_ready_for_render
    # Omission is allowed only with this date's explicit resilience report.
    if feature_ready_for_render(script, today):
        # Check approved sound before spending on any voices for this feature.
        (BASE_DIR / "_tmp_audio").mkdir(exist_ok=True)
        prepare_cue(BASE_DIR / "_tmp_audio" / "jamie_preflight.mp3")
    dialogue = iter_dialogue(script)
    render_items = _build_eleven_render_items(dialogue) if AUDIO_BACKEND == "eleven" else merge_dialogue_for_tts(dialogue, max_chars=TTS_MERGE_MAX_CHARS)

    cast_preparer = globals().get('prepare_episode_cast')
    if callable(cast_preparer):
        cast_preparer(render_items)

    run_tmp = TMP_AUDIO_DIR / today
    if run_tmp.exists():
        shutil.rmtree(run_tmp, ignore_errors=True)
    run_tmp.mkdir(parents=True, exist_ok=True)

    concat_files: List[Path] = []
    assembly_markers = [{"kind": "segment", "segment": 1, "start_index": 0}]
    assembly_segment = 1

    silence_path = run_tmp / "silence_turn.mp3"
    reaction_pause_path = run_tmp / "silence_reaction.mp3"
    quote_pause_path = run_tmp / "silence_forwardable.mp3"
    sponsor_pause_path = run_tmp / "silence_sponsor.mp3"
    AudioSegment.silent(duration=INTER_TURN_SILENCE_MS).export(silence_path, format="mp3", bitrate="192k")
    AudioSegment.silent(duration=REACTION_PAUSE_MS).export(reaction_pause_path, format="mp3", bitrate="192k")
    AudioSegment.silent(duration=FORWARDABLE_PAUSE_MS).export(quote_pause_path, format="mp3", bitrate="192k")
    AudioSegment.silent(duration=320).export(sponsor_pause_path, format="mp3", bitrate="192k")

    intro_stinger_seg: Optional[AudioSegment] = None
    outro_seg: Optional[AudioSegment] = None
    transition_seg: Optional[AudioSegment] = None
    danger_sting_seg: Optional[AudioSegment] = None

    if intro_asset is not None:
        intro_stinger_seg = load_stinger(
            intro_asset,
            ms=INTRO_STINGER_MS,
            target_dbfs=STINGER_TARGET_DBFS,
            fade_in_ms=INTRO_FADE_IN_MS,
            fade_out_ms=INTRO_FADE_OUT_MS,
        )

    if outro_asset is not None:
        outro_seg = load_stinger(
            outro_asset,
            ms=OUTRO_MS,
            target_dbfs=OUTRO_TARGET_DBFS,
            fade_in_ms=OUTRO_FADE_IN_MS,
            fade_out_ms=OUTRO_FADE_OUT_MS,
        )

    if transition_asset is not None:
        transition_seg = load_stinger(
            transition_asset,
            ms=TRANSITION_MS,
            target_dbfs=float(os.getenv("TRANSITION_TARGET_DBFS", "-16.0")),
            fade_in_ms=TRANSITION_FADE_IN_MS,
            fade_out_ms=TRANSITION_FADE_OUT_MS,
        )

    from specialty_audio.mixer import reviewed_signature
    signature_audit = {}
    signature = reviewed_signature(audit=signature_audit)
    if signature is not None:
        transition_seg = signature
    from specialty_audio.studio_package import load_package, asset_audit
    studio_clips, studio_audit = load_package()
    if studio_clips:
        transition_seg = studio_clips['transition']
        signature_audit = asset_audit(studio_audit, 'transition')
    sound_design_attempts = [signature_audit, studio_audit]

    # No automatic danger stings based on news keywords.

    _safe_print(" >> 🎙️ RECORDING (TTS + assembly)...")

    seg_idx = 0
    intro_done = False
    pending_intro_bed = False
    pending_segment_bed = False

    from dialogue_direction import boundary_pause
    pause_assets = {}
    from rufus_audio import entrance_due, prepare_entrance
    rufus_entrance_played = False
    jamie_entrance_played = False
    rufus_atmosphere_played = False
    from specialty_audio.mixer import mix_reviewed_bed, mix_welcome_music
    from holiday_audio import DATE as CHRISTMAS_DATE, prepare_effect, mix_dispatch

    def add_holiday_effect(name, kind):
        if today != CHRISTMAS_DATE:
            return
        audit = {}
        cue = prepare_effect(today, name, run_tmp / f"christmas_{name}.mp3", audit)
        sound_design_attempts.append(audit)
        if cue is not None:
            assembly_markers.append({"kind": kind, "sound_design": audit, "segment": assembly_segment,
                                     "start_index": len(concat_files), "end_index": len(concat_files) + 1})
            concat_files.append(cue)
    from yearend_countdown import DATES as YE_DATES, rank_in as yearend_rank
    from yearend_audio import prepare as prepare_yearend
    yearend_played = set()

    def add_yearend_effect(name, kind):
        if today not in YE_DATES or kind in yearend_played:
            return
        yearend_played.add(kind)
        audit = {}
        cue = prepare_yearend(today, name, run_tmp / f"{kind}.mp3", audit)
        sound_design_attempts.append(audit)
        if cue is not None:
            assembly_markers.append({"kind": kind, "sound_design": audit, "segment": assembly_segment,
                                     "start_index": len(concat_files), "end_index": len(concat_files) + 1})
            concat_files.append(cue)

    for render_index, (speaker, text) in enumerate(render_items):
        if speaker == "MUSIC":
            if not intro_done:
                # Guaranteed audible intro stinger
                if intro_stinger_seg is not None:
                    p = run_tmp / "intro_stinger.mp3"
                    intro_stinger_seg.export(p, format="mp3", bitrate="192k")
                    assembly_markers.append({"kind": "intro", "start_index": len(concat_files), "end_index": len(concat_files) + 1})
                    concat_files.append(p)
                    concat_files.append(silence_path)
                add_holiday_effect("bells", "christmas_bells")
                add_yearend_effect("intro", "yearend_opening")
                pending_intro_bed = True
                intro_done = True
            else:
                assembly_segment += 1
                assembly_markers.append({"kind": "segment", "segment": assembly_segment, "start_index": len(concat_files)})
                if transition_seg is not None:
                    p = run_tmp / f"transition_{uuid.uuid4().hex[:8]}.mp3"
                    from transition_variation import story_transition
                    transition_take, transition_audit = story_transition(
                        transition_seg, signature_audit, assembly_segment, today)
                    transition_take.export(p, format="mp3", bitrate="192k")
                    assembly_markers.append({"kind": "transition", "sound_design": transition_audit, "segment": assembly_segment, "start_index": len(concat_files), "end_index": len(concat_files) + 1})
                    concat_files.append(p)
                    concat_files.append(sponsor_pause_path)
                    pending_segment_bed = False
                else:
                    concat_files.append(silence_path)
            continue

        # Rank stings follow the spoken script, not a guessed chapter count.
        rank = yearend_rank(text) if today in YE_DATES and isinstance(text, str) else None
        if rank:
            add_yearend_effect("rank", f"yearend_rank_{rank}")
        if today == YE_DATES[-1] and isinstance(text, str) and "Happy New Year, from all of us at The AI Edge" in text:
            add_yearend_effect("midnight", "yearend_midnight")

        if speaker == "SCENE":
            scene = text
            seg_idx += 1
            raw_path = run_tmp / f"{today}_scene_{seg_idx:04d}_dialogue_raw.mp3"
            _eleven_dialogue_to_file(scene, raw_path)
            post_process_tts_mp3(raw_path)
            final_voice_path = raw_path
            scene_text = " ".join([t for _, t in scene])
            mixed_scene_path = run_tmp / f"{today}_scene_{seg_idx:04d}_mix.mp3"

            if any(k in (scene_text or "").lower() for k in ["lawsuit", "ban", "security", "breach", "regulation", "warning", "risk"]) and danger_sting_seg is not None:
                p = run_tmp / f"danger_{uuid.uuid4().hex[:8]}.mp3"
                danger_sting_seg.export(p, format="mp3", bitrate="192k")
                concat_files.append(p)
                concat_files.append(silence_path)

            scene_low = (scene_text or "").lower()
            if any(k in scene_low for k in ["lawsuit", "ban", "security", "breach", "regulation", "warning", "risk"]) and danger_sting_seg is not None and "the ledger" not in scene_low:
                p = run_tmp / f"danger_{uuid.uuid4().hex[:8]}.mp3"
                danger_sting_seg.export(p, format="mp3", bitrate="192k")
                concat_files.append(p)
                concat_files.append(silence_path)

            if pending_intro_bed and intro_asset is not None:
                pending_intro_bed = False
                voice_seg = AudioSegment.from_file(final_voice_path)
                bed = AudioSegment.from_file(intro_asset)
                bed = bed[:min(INTRO_BED_MS, len(voice_seg))]
                bed = match_level(bed, target_dbfs=MUSIC_TARGET_DBFS - 4.0).fade_out(min(INTRO_BED_FADE_OUT_MS, 1000))
                ducked = duck_music_under_voice(
                    voice=voice_seg,
                    music=bed,
                    threshold_dbfs=DUCK_THRESHOLD_DBFS,
                    duck_db=DUCK_AMOUNT_DB + 7.0,
                    window_ms=DUCK_WINDOW_MS,
                )
                ducked.export(mixed_scene_path, format="mp3", bitrate="192k")
                concat_files.append(mixed_scene_path)
            elif pending_segment_bed and transition_seg is not None:
                pending_segment_bed = False
                voice_seg = AudioSegment.from_file(final_voice_path)
                bed = transition_seg[:min(SEGMENT_BED_MS, len(voice_seg))]
                bed = match_level(bed, target_dbfs=MUSIC_TARGET_DBFS - 5.0).fade_out(min(SEGMENT_BED_FADE_OUT_MS, 650))
                ducked = duck_music_under_voice(
                    voice=voice_seg,
                    music=bed,
                    threshold_dbfs=DUCK_THRESHOLD_DBFS,
                    duck_db=DUCK_AMOUNT_DB + 8.0,
                    window_ms=DUCK_WINDOW_MS,
                )
                ducked.export(mixed_scene_path, format="mp3", bitrate="192k")
                concat_files.append(mixed_scene_path)
            elif _mix_brand_bed_if_needed(final_voice_path, scene_text, "ALEX", mixed_scene_path):
                concat_files.append(mixed_scene_path)
            else:
                concat_files.append(final_voice_path)

            if is_forwardable_line_text(scene_text):
                concat_files.append(quote_pause_path)
            elif INTERRUPTION_CUE_RE.search(scene_text or "") or REACTION_CUE_RE.search(scene_text or ""):
                concat_files.append(reaction_pause_path)
            else:
                scene_pause = run_tmp / f"scene_pause_{uuid.uuid4().hex[:8]}.mp3"
                AudioSegment.silent(duration=max(INTER_TURN_SILENCE_MS, ELEVEN_SCENE_PAUSE_MS)).export(scene_pause, format="mp3", bitrate="192k")
                concat_files.append(scene_pause)
            continue

        chunks = chunk_text(text, max_chars=_tts_chunk_max_chars(speaker))

        for chunk_index, chunk in enumerate(chunks):
            seg_idx += 1
            raw_path = run_tmp / f"{today}_seg_{seg_idx:04d}_{speaker.lower()}_raw.mp3"
            _render_spoken_chunk_to_file(chunk, speaker, raw_path)
            post_process_tts_mp3(raw_path)

            final_voice_path = raw_path
            from hybrid_tts_router_v3_1 import infer_mood
            performance_mood = infer_mood(chunk, speaker)
            tempo_factor, level_delta = performance_settings(chunk, speaker, performance_mood)
            speaker_speed = _voice_speed(speaker) * tempo_factor
            if abs(speaker_speed - 1.0) > 1e-6:
                sped_path = run_tmp / f"{today}_seg_{seg_idx:04d}_{speaker.lower()}_spd.mp3"
                apply_speed_ffmpeg(raw_path, sped_path, speaker_speed)
                post_process_tts_mp3(sped_path)
                final_voice_path = sped_path

            gain_db = _voice_gain_db(speaker) + level_delta
            if abs(gain_db) > 0.01:
                gained_path = run_tmp / f"{today}_seg_{seg_idx:04d}_{speaker.lower()}_gain.mp3"
                voice_seg = AudioSegment.from_file(final_voice_path).apply_gain(gain_db)
                voice_seg.export(gained_path, format="mp3", bitrate="192k")
                final_voice_path = gained_path

            atmosphere_audit = {}
            if speaker == "RUFUS" and assembly_segment == 3 and not rufus_atmosphere_played:
                atmosphere = None
                if today == CHRISTMAS_DATE:
                    atmosphere = mix_dispatch(today, final_voice_path,
                        run_tmp / f"christmas_dispatch_{seg_idx}.mp3", chunk, atmosphere_audit)
                    if atmosphere is None:
                        sound_design_attempts.append(dict(atmosphere_audit, speech_chunk=seg_idx))
                        atmosphere_audit = {}
                if atmosphere is None:
                    atmosphere = mix_reviewed_bed(final_voice_path,
                        run_tmp / f"rufus_atmosphere_{seg_idx}.mp3", chunk, audit=atmosphere_audit)
                sound_design_attempts.append(dict(atmosphere_audit, speech_chunk=seg_idx))
                if atmosphere is not None:
                    final_voice_path = atmosphere
                    rufus_atmosphere_played = True

            mixed_voice_path = run_tmp / f"{today}_seg_{seg_idx:04d}_{speaker.lower()}_mix.mp3"
            sponsor_chunk = any(
                marker in (chunk or "").lower()
                for marker in ("the ledger", "t-h-e-l-e-d-g-r", "subscribe")
            )
            if sponsor_chunk and _mix_brand_bed_if_needed(final_voice_path, chunk, speaker, mixed_voice_path):
                final_voice_path = mixed_voice_path

            if sponsor_chunk:
                concat_files.append(sponsor_pause_path)
                # A sponsor at a segment boundary must not inherit another bed.
                pending_intro_bed = False
                pending_segment_bed = False

            if pending_intro_bed and not sponsor_chunk:
                welcome_audit = {}
                welcome_mix = mix_welcome_music(final_voice_path,
                    run_tmp / f"welcome_music_{seg_idx}.mp3", audit=welcome_audit)
                sound_design_attempts.append(dict(welcome_audit, speech_chunk=seg_idx))
                if welcome_mix is not None:
                    final_voice_path = welcome_mix
                    pending_intro_bed = False
            speech_start_index = len(concat_files)
            if pending_intro_bed and intro_asset is not None:
                pending_intro_bed = False
                voice_seg = AudioSegment.from_file(final_voice_path)
                bed = AudioSegment.from_file(intro_asset)
                bed = bed[:min(INTRO_BED_MS, len(voice_seg))]
                bed = match_level(bed, target_dbfs=MUSIC_TARGET_DBFS - 4.5).fade_out(min(INTRO_BED_FADE_OUT_MS, 1000))
                ducked = duck_music_under_voice(
                    voice=voice_seg,
                    music=bed,
                    threshold_dbfs=DUCK_THRESHOLD_DBFS,
                    duck_db=DUCK_AMOUNT_DB + 7.0,
                    window_ms=DUCK_WINDOW_MS,
                )
                mix_path = run_tmp / f"{today}_seg_{seg_idx:04d}_introbed_mix.mp3"
                ducked.export(mix_path, format="mp3", bitrate="192k")
                concat_files.append(mix_path)
            elif pending_segment_bed and transition_seg is not None:
                pending_segment_bed = False
                voice_seg = AudioSegment.from_file(final_voice_path)
                bed = transition_seg[:min(SEGMENT_BED_MS, len(voice_seg))]
                bed = match_level(bed, target_dbfs=MUSIC_TARGET_DBFS - 5.0).fade_out(min(SEGMENT_BED_FADE_OUT_MS, 600))
                ducked = duck_music_under_voice(
                    voice=voice_seg,
                    music=bed,
                    threshold_dbfs=DUCK_THRESHOLD_DBFS,
                    duck_db=DUCK_AMOUNT_DB + 5.0,
                    window_ms=DUCK_WINDOW_MS,
                )
                mix_path = run_tmp / f"{today}_seg_{seg_idx:04d}_segmentbed_mix.mp3"
                ducked.export(mix_path, format="mp3", bitrate="192k")
                concat_files.append(mix_path)
            else:
                concat_files.append(final_voice_path)

            next_speaker, next_text = render_items[render_index + 1] if render_index + 1 < len(render_items) else ("", "")
            continuing = chunk_index + 1 < len(chunks)
            if continuing:
                next_speaker, next_text = speaker, chunks[chunk_index + 1]
            edit = boundary_pause(chunk, speaker, str(next_text), next_speaker,
                                  performance_mood, INTER_TURN_SILENCE_MS, continuing)
            assembly_markers.append({"kind": "speech", "segment": assembly_segment, "speaker": speaker, "text": chunk, "sound_design": atmosphere_audit, "performance_mood": performance_mood, "tempo_factor": tempo_factor, "speed": speaker_speed, "level_delta_db": level_delta, "pause_requested_ms": edit["milliseconds"], "pause_reason": edit["reason"], "start_index": speech_start_index, "end_index": len(concat_files)})
            if not continuing and entrance_due(speaker, text, assembly_segment, rufus_entrance_played):
                # Once, after Alex's complete handoff, never under spoken words.
                rufus_entrance_played = True
                entrance_audit = {}
                entrance = prepare_entrance(run_tmp / "rufus_entrance.mp3", audit=entrance_audit)
                sound_design_attempts.append(entrance_audit)
                if entrance is not None:
                    assembly_markers.append({"kind": "rufus_entrance", "sound_design": entrance_audit, "segment": assembly_segment,
                                             "start_index": len(concat_files), "end_index": len(concat_files) + 1})
                    concat_files.append(entrance)
            from jamie_transformation import HANDOFF as JAMIE_HANDOFF, prepare_cue
            if not continuing and not jamie_entrance_played and speaker == "ALEX" and JAMIE_HANDOFF in text:
                jamie_entrance_played = True
                cue, cue_audit = prepare_cue(run_tmp / "jamie_entrance.mp3")
                sound_design_attempts.append(cue_audit)
                assembly_markers.append({"kind": "jamie_entrance", "sound_design": cue_audit,
                                         "segment": assembly_segment, "start_index": len(concat_files),
                                         "end_index": len(concat_files) + 1})
                concat_files.append(cue)
                add_holiday_effect("gift", "christmas_gift_unwrap")
            if sponsor_chunk:
                concat_files.append(sponsor_pause_path)
            else:
                pause_ms = edit["milliseconds"]
                if pause_ms == 0:
                    # A written cut-in joins complete voice takes without an added gap.
                    continue
                if pause_ms not in pause_assets:
                    pause_assets[pause_ms] = run_tmp / f"dialogue_pause_{pause_ms}.mp3"
                    AudioSegment.silent(duration=pause_ms).export(pause_assets[pause_ms], format="mp3", bitrate="192k")
                concat_files.append(pause_assets[pause_ms])

    if outro_seg is not None:
        concat_files.append(silence_path)
        add_holiday_effect("bells", "christmas_farewell")
        if today == YE_DATES[-1]:
            add_yearend_effect("midnight", "yearend_midnight")
            add_yearend_effect("celebration", "yearend_celebration")
        elif today in YE_DATES:
            add_yearend_effect("intro", "yearend_farewell")
        p = run_tmp / "outro.mp3"
        outro_seg.export(p, format="mp3", bitrate="192k")
        assembly_markers.append({"kind": "outro", "start_index": len(concat_files), "end_index": len(concat_files) + 1})
        concat_files.append(p)

    from conversation_overlap import prepare_overlaps
    concat_files, assembly_markers, overlap_report = prepare_overlaps(
        concat_files, assembly_markers, run_tmp, today)

    _safe_print(f" >> 🎚️ STITCHING ({STITCH_METHOD})...")
    stitch_audio(concat_files, final_mp3)

    _safe_print(" >> 🎛️ MASTERING (loudness normalize)...")
    mastered = run_tmp / f"{today}_mastered.mp3"
    master_final_audio_ffmpeg(final_mp3, mastered)
    shutil.copyfile(mastered, final_mp3)

    final_audio = AudioSegment.from_mp3(final_mp3)
    duration_seconds = int(len(final_audio) / 1000)
    minutes = duration_seconds / 60.0
    from production_standards import require_duration
    require_duration(len(final_audio) / 1000.0, today)
    _safe_print(f" ✅ EPISODE COMPLETE: {final_mp3.name} ({minutes:.2f} minutes)")

    SHORTFALL_TOLERANCE_SECONDS = 30
    OVERAGE_TOLERANCE_SECONDS = 20
    assembly_padding_seconds = 0.0

    if not MIN_MINUTES <= minutes <= MAX_MINUTES:
        _safe_print(f"Runtime advisory: {minutes:.2f} minutes; preserving complete audio at natural speed.")

    try:
        from audio_engineering import write_engineering_report
        write_engineering_report(final_mp3, Path("audio_engineering_report.json"))
    except Exception as exc:
        _safe_print(f" ⚠️ Engineering report unavailable; paid master preserved: {type(exc).__name__}")

    provisional_tracking = build_episode_tracking_payload(
        date_str=today,
        episode_title=stories[0].get("headline", RSS_SETTINGS["title"]),
        listen_url=LISTEN_URL,
        subscribe_url=THELEDGR_SUBSCRIBE_URL,
        experiments=experiments,
    )
    pack = generate_marketing_pack(stories, today, LISTEN_URL, tracking=provisional_tracking, experiments=experiments)
    feed_title = _maybe_append_date(pack.get("yt_title", RSS_SETTINGS["title"]), today)
    tracking = build_episode_tracking_payload(
        date_str=today,
        episode_title=feed_title,
        listen_url=LISTEN_URL,
        subscribe_url=THELEDGR_SUBSCRIBE_URL,
        experiments=experiments,
    )
    pack = generate_marketing_pack(stories, today, LISTEN_URL, tracking=tracking, experiments=experiments)

    timeline = {}
    try:
        from production_assets import build_timeline
        timeline = build_timeline(concat_files, assembly_markers, len(final_audio) / 1000.0, assembly_padding_seconds)
        (AUDIO_DIR / f"podcast_{today}.timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        _safe_print(f" ⚠️ Measured chapter timing unavailable; using word-share estimate: {exc}")

    try:
        sound_events = []
        for row in timeline.get("rows", []):
            design = row.get("sound_design") or {}
            if design.get("applied"):
                sound_events.append(dict(design, start=row["start"],
                    end=min(row["end"], row["start"] + design["duration_seconds"]),
                    kind=row["kind"]))
            elif row.get("kind") == "rufus_entrance":
                sound_events.append(dict(row, asset="rufus_entrance.mp3", provider="elevenlabs"))
        Path("sound_design_report.json").write_text(json.dumps({
            "basis": "assembly provenance; timestamps scaled to master; not a listening review",
            "attempts": sound_design_attempts, "events": sound_events,
        }, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        _safe_print(f" Sound design report unavailable: {type(exc).__name__}")

    companion_files = _write_episode_companion_files(
        script,
        today,
        feed_title,
        duration_seconds,
        timeline=timeline,
    )

    audio_qa = _write_audio_qa_report(
        final_audio, script, intro_present=intro_stinger_seg is not None,
        outro_present=outro_seg is not None, timeline=timeline,
    )

    try:
        from production_review import write_review
        write_review(stories, timeline)
    except Exception as exc:
        _safe_print(f"Review report unavailable; completed audio preserved: {type(exc).__name__}")

    TRACKING_SUMMARY_PATH.write_text(json.dumps(tracking, indent=2, ensure_ascii=False), encoding="utf-8")

    forwardable_moments = extract_forwardable_moments(script, stories=stories, max_items=4)
    FORWARDABLE_MOMENTS_PATH.write_text(json.dumps(forwardable_moments, indent=2, ensure_ascii=False), encoding="utf-8")

    show_notes = build_episode_show_notes(tracking, pack, stories)
    case_path = BASE_DIR / "jamie_transformation_case.json"
    if case_path.exists():
        case = json.loads(case_path.read_text())
        if case.get("episode_date") == today:
            show_notes += "\n\nJamie's AI Transformation — source: " + case["source_url"]
            show_notes += "\nCase date: " + case["case_date"] + "; evidence: " + case["result_basis"]


    _write_sidecar_meta_for_date(today, title=feed_title, description=show_notes)

    viral_caption = "\n".join([
        (pack.get("tweet1", "") or "").strip(),
        "",
        (pack.get("tweet2", "") or "").strip(),
        "",
        (pack.get("hashtags", "") or "").strip(),
    ]).strip()

    (BASE_DIR / "viral_caption.txt").write_text(viral_caption, encoding="utf-8")
    (BASE_DIR / "marketing_pack.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")

    meta = {
        "date": today,
        "title": feed_title,
        "listen_url": LISTEN_URL,
        "minutes": round(minutes, 2),
        "audio_file": final_mp3.name,
        "audio_url": AUDIO_BASE_URL + final_mp3.name,
        "stories": stories,
        "marketing_pack": pack,
        "duration_seconds": duration_seconds,
        "show_notes": show_notes,
        "tracking": tracking,
        "experiments": experiments,
        "model_version": MODEL_VERSION,
        "forwardable_moments": forwardable_moments,
        "learning_promise": json.loads(LEARNING_PROMISE_PATH.read_text(encoding="utf-8")) if LEARNING_PROMISE_PATH.exists() else build_episode_learning_promise(stories),
        "episode_aircheck": json.loads(EPISODE_AIRCHECK_PATH.read_text(encoding="utf-8")) if EPISODE_AIRCHECK_PATH.exists() else {},
        "sponsor_delivery_report": json.loads(SPONSOR_DELIVERY_REPORT_PATH.read_text(encoding="utf-8")) if SPONSOR_DELIVERY_REPORT_PATH.exists() else {},
        "listener_poll": json.loads(LISTENER_POLL_PATH.read_text(encoding="utf-8")) if LISTENER_POLL_PATH.exists() else {},
        "companion_files": companion_files,
        "audio_qa": audio_qa,
    }
    (BASE_DIR / "episode_metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    update_feed_xml(meta)
    run_marketing_pipeline()

    if timeline:
        try:
            from production_assets import export_promo_assets
            promo_report = export_promo_assets(final_mp3, timeline, today, BASE_DIR / "assets/rss/cover_trio_master.png")
            (BASE_DIR / "promo_assets_report.json").write_text(json.dumps(promo_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            _safe_print(f" ✅ Promotional assets processed; new TTS calls=0; warnings={len(promo_report['warnings'])}")
        except Exception as exc:
            _safe_print(f" ⚠️ Promotional assets incomplete; episode remains publishable: {exc}")

    if CLEANUP_TEMP:
        shutil.rmtree(run_tmp, ignore_errors=True)


if __name__ == "__main__":
    produce_episode()




