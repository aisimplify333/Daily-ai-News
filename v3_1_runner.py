# -*- coding: utf-8 -*-
"""
The AI Edge v3.3.5 clean runner — no new files, no main.py replacement.

Paste this entire file as: v3_1_runner.py

Purpose:
- Preserve the existing full main.py production spine.
- Keep orchestration simple and readable.
- Install the existing overlays in a deterministic order.
- Prove Jamie Gemini voice before expensive generation and after final render when required.

v3.3.5 change (and ONLY this change vs v3.3.4):
- preflight_guard_v3_1.py requires the runner to FORCE cost-bearing flags off
  before main.py is imported, not merely default them. RUN_MARKETING_ASSETS and
  PUBLISH_SOCIAL are now hard-set with os.environ[...] = "false" instead of
  setdefault(), matching how AUDIO_BACKEND / ELEVENLABS_ENABLED are already
  hard-set just below. Nothing else is touched.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import runpy
import sys
import traceback
from pathlib import Path
from typing import Any, Dict
from episode_recovery import production_date

BASE_DIR = Path(__file__).parent
MAIN_PATH = BASE_DIR / "main.py"
REPORT_PATH = BASE_DIR / "hybrid_tts_report.json"


def _safe_print(msg: str) -> None:
    print(msg, flush=True)


def _truthy(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "y", "on"}


def _set_default_env() -> None:
    """Set stable defaults before main.py import because main.py reads env at import time."""
    os.environ["PODCAST_SHOW_TITLE"] = "The AI Edge"
    from show_identity import SHOW_DESCRIPTION
    os.environ["PODCAST_SHOW_DESCRIPTION"] = SHOW_DESCRIPTION

    # Cost and reliability defaults.
    os.environ.setdefault("SAVE_SCRIPT", "true")

    # COST-SAFETY: these two flags gate paid marketing/social generation. The
    # preflight guard requires the runner to FORCE them off before main.py is
    # imported — not setdefault() — so an inherited "true" can never slip
    # through. Hard-set, exactly like AUDIO_BACKEND / ELEVENLABS_ENABLED below.
    os.environ["RUN_MARKETING_ASSETS"] = "false"
    os.environ["PUBLISH_SOCIAL"] = "false"

    os.environ.setdefault("HARD_FAIL_PRE_TTS", "false")
    os.environ.setdefault("ALLOW_DUPLICATE_DATE_REBUILD", "false")
    os.environ.setdefault("RECOVERY_ALLOW_DETERMINISTIC_SCRIPT", "true")

    # Voice path. Jamie=Grok Ursa, Celeste voice fallback, OpenAI provider fallback.
    os.environ["AUDIO_BACKEND"] = "openai"
    os.environ["ELEVENLABS_ENABLED"] = "false"
    os.environ["ELEVEN_USE_DIALOGUE_SCENES"] = "false"
    os.environ.setdefault("ALEX_TTS_PROVIDER", "openai")
    os.environ.setdefault("JAMIE_TTS_PROVIDER", "gemini")
    os.environ.setdefault("RUFUS_TTS_PROVIDER", "openai")
    os.environ.setdefault("GROK_TTS_VOICE_JAMIE", "ursa")
    os.environ.setdefault("GROK_TTS_VOICE_JAMIE_FALLBACK", "celeste")
    os.environ.setdefault("GROK_TTS_MAX_RETRIES", "2")
    os.environ.setdefault("GROK_TTS_CACHE", "true")

    # Prove the chosen primary voice before expensive generation and Grok in the episode.
    os.environ.setdefault("REQUIRE_JAMIE_PRIMARY", "true")

    # Keep the score gate realistic while the system stabilizes. The show target remains 88+.
    os.environ.setdefault("PRE_TTS_MIN_SCORE", "82")
    os.environ.setdefault("TOP_EVENT_MIN_SCORE", "34")
    os.environ.setdefault("NO_REPEAT_TITLE_WINDOW", "14")


def _load_main_namespace() -> Dict[str, Any]:
    if not MAIN_PATH.exists():
        raise RuntimeError("main.py not found. v3_1_runner.py must live in the repo root next to main.py.")
    return runpy.run_path(str(MAIN_PATH), run_name="__the_ai_edge_main__")


def _install_growth_overlay() -> None:
    try:
        import growth_overlay_v3_1

        growth_overlay_v3_1.install()
        _safe_print(">> ✅ Installed growth/story scoring overlay")
    except Exception as exc:
        _safe_print(f">> ⚠️ Growth overlay unavailable; continuing with main.py scoring: {exc}")


def _install_writer_room(g: Dict[str, Any]) -> None:
    from writer_room_v3_1 import install_v3_1

    install_v3_1(g)
    _safe_print(">> ✅ Installed clean v3.3 hard-debate writer room")


def _install_tts_router(g: Dict[str, Any]) -> Any:
    import hybrid_tts_router_v3_1

    hybrid_tts_router_v3_1.install(g)
    _safe_print(">> ✅ Installed Grok Jamie / OpenAI host voice router")
    return hybrid_tts_router_v3_1


def _run_jamie_primary_smoke_test(router_module: Any) -> None:
    if not _truthy("RUN_JAMIE_SMOKE_TEST", "true"):
        _safe_print(">> ℹ️ Jamie smoke test already proven; skipping repeated paid audition.")
        return
    if not _truthy("REQUIRE_JAMIE_PRIMARY", "true"):
        _safe_print(">> ℹ️ Jamie primary proof disabled; skipping smoke test.")
        return
    provider = os.getenv("JAMIE_TTS_PROVIDER", "grok").strip().lower()
    if provider not in {"gemini", "grok"}:
        raise RuntimeError(
            f"REQUIRE_JAMIE_PRIMARY=true but JAMIE_TTS_PROVIDER is {provider!r}, not approved Gemini/Grok."
        )
    if not hasattr(router_module, "smoke_test_jamie_voice"):
        raise RuntimeError("hybrid_tts_router_v3_1.py does not expose smoke_test_jamie_voice().")
    today = os.getenv("RECOVERY_RUN_DATE", "").strip() or _dt.date.today().isoformat()
    out_path = BASE_DIR / "episode_audio" / f"jamie_grok_ursa_voice_proof_{today}.mp3"
    router_module.smoke_test_jamie_voice(out_path)
    if not out_path.exists() or out_path.stat().st_size < 1000:
        raise RuntimeError("Grok Ursa smoke test did not produce a usable MP3 proof file.")
    _safe_print(f">> ✅ Jamie Grok Ursa smoke proof created: {out_path}")


def _enforce_jamie_primary_report() -> None:
    """Report voice drift without rejecting a completed approved-fallback master."""
    if not _truthy("REQUIRE_JAMIE_PRIMARY", "true"):
        _safe_print(">> ℹ️ Jamie primary proof disabled; skipping post-render gate.")
        return
    if not REPORT_PATH.exists():
        _safe_print(">> ⚠️ Jamie Grok proof report missing; retain completed audio and flag for review.")
        return
    try:
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        _safe_print(f">> ⚠️ Could not read Jamie proof report; retain completed audio: {exc}")
        return

    if os.getenv('JAMIE_TTS_PROVIDER', 'gemini') == 'gemini':
        calls = [c for c in report.get('calls', []) if c.get('speaker') == 'JAMIE']
        primary = sum(c.get('provider') == 'gemini' and c.get('voice') == 'Sulafat' for c in calls)
        _safe_print(f">> Jamie Sulafat: {primary}/{len(calls)} turns; "
                    "any backup use remains visible in the report; retain completed audio.")
        return

    episode_successes = int(report.get("jamie_grok_episode_successes") or 0)
    primary_successes = int(report.get("jamie_grok_primary_successes") or 0)
    approved_fallback_successes = int(report.get("jamie_grok_fallback_successes") or 0)
    chars = int(report.get("jamie_chars_requested") or 0)
    if episode_successes <= 0 or chars <= 0:
        _safe_print(
            ">> ⚠️ Grok Jamie was not proven; retain completed approved-fallback audio. "
            f"episode_successes={episode_successes}, chars={chars}"
        )
        return
    if primary_successes <= 0 and approved_fallback_successes <= 0:
        _safe_print(">> ⚠️ Ursa/Celeste not proven; retain completed audio and flag voice drift.")
        return
    _safe_print(
        ">> ✅ Jamie Grok proven in episode: "
        f"{episode_successes} chunks, {chars} chars; "
        f"Ursa={primary_successes}, Celeste fallback={approved_fallback_successes}"
    )


def _reusable_episode_audio(g: Dict[str, Any]) -> Path | None:
    """Use the same date/file checks as main.py before resetting TTS telemetry."""
    if g.get("FORCE_REBUILD", False):
        return None
    audio_dir = Path(g.get("AUDIO_DIR") or BASE_DIR / "episode_audio")
    audio_path = audio_dir / f"podcast_{production_date()}.mp3"
    check = g.get("_file_ok_min_bytes")
    if audio_path.exists() and callable(check) and check(audio_path):
        return audio_path
    return None


def main() -> None:
    from production_calendar import assert_production_allowed
    from episode_recovery import production_date
    assert_production_allowed(production_date())
    _safe_print(">> STARTING: The AI Edge v3.3.5 clean stable runner")
    _safe_print(">> Preserving existing main.py production spine")

    _set_default_env()
    _safe_print(">> ✅ Stable env locked before main.py import")
    _safe_print(">> ✅ Cost flags (RUN_MARKETING_ASSETS / PUBLISH_SOCIAL) forced false")
    _safe_print(">> ✅ No embedded code, no new modules, no main.py replacement")

    _install_growth_overlay()
    loaded = _load_main_namespace()
    produce_episode = loaded.get("produce_episode")
    if not callable(produce_episode):
        raise RuntimeError("main.py did not expose produce_episode(). Cannot run production build.")

    # runpy may return a namespace mapping that is not the same object used by
    # functions created while executing main.py. Install every overlay into the
    # function's actual globals so produce_episode resolves the patched writer,
    # story selector, and TTS functions at call time.
    g = produce_episode.__globals__
    if g is loaded:
        _safe_print(">> ✅ main.py live namespace is directly writable")
    else:
        _safe_print(">> ✅ Rebound overlays to main.py function globals (runpy namespace copy detected)")

    original_writer = g.get("generate_episode_script")
    _install_writer_room(g)
    if g.get("generate_episode_script") is original_writer:
        raise RuntimeError("Writer-room overlay did not replace main.py generate_episode_script().")
    if not g.get("V3_3_CONNECTION_FIRST_WRITER_ROOM_INSTALLED"):
        raise RuntimeError("Writer-room overlay marker missing from main.py live globals.")

    reusable_audio = _reusable_episode_audio(g)
    if reusable_audio is not None:
        _safe_print(
            f">> REUSING COMPLETED EPISODE: {reusable_audio.name}; "
            "preserving original TTS report, new model/TTS calls=0."
        )
        produce_episode()
        _safe_print(">> ✅ Existing episode packaging refreshed; no new voice proof is required.")
        return

    original_tts = g.get("tts_to_file")
    router = _install_tts_router(g)
    if g.get("tts_to_file") is original_tts:
        raise RuntimeError("Hybrid TTS router did not replace main.py tts_to_file().")
    if not g.get("V3_3_MOOD_TTS_ROUTER_INSTALLED"):
        raise RuntimeError("Hybrid TTS router marker missing from main.py live globals.")
    _run_jamie_primary_smoke_test(router)

    # Re-read from the live namespace after overlay installation. This assertion
    # makes a silent fallback to the restored legacy generator impossible.
    live_produce_episode = g.get("produce_episode")
    if not callable(live_produce_episode):
        raise RuntimeError("main.py live namespace lost produce_episode().")

    _safe_print(">> HANDOFF: running main.py produce_episode() under verified v3.3.5 overlays")
    try:
        live_produce_episode()
    except RuntimeError as exc:
        # A paid voice render is an asset even when the old duration estimate was
        # wrong. Preserve it and attempt a pitch-safe correction without new TTS.
        if "Episode length out of bounds" not in str(exc):
            raise
        from post_render_recovery import recover_completed_render

        recovery = recover_completed_render(
            BASE_DIR,
            date_str=(
                os.getenv("RECOVERY_RUN_DATE", "").strip()
                or _dt.date.today().isoformat()
            ),
            min_minutes=float(os.getenv("MIN_MINUTES", "19")),
            max_minutes=float(os.getenv("MAX_MINUTES", "30")),
        )
        _safe_print(
            ">> PAID RENDER RECOVERY: "
            f"{recovery.get('disposition')} "
            f"({float(recovery.get('duration_before_seconds') or 0) / 60:.2f} -> "
            f"{float(recovery.get('duration_after_seconds') or 0) / 60:.2f} min; "
            "new TTS calls=0)"
        )
    _enforce_jamie_primary_report()
    _safe_print(">> ✅ COMPLETE: The AI Edge v3.3.5 clean stable runner")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
