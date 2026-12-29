"""Owner-authorized Dec 29–31 retrospective: original dates, not fresh news."""
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlsplit

from yearend_countdown import DATES, cards

PACKET = Path(__file__).resolve().parent / "producer_desk" / "2026-year-end-retrospective-slate.json"
APPROVED_DOMAINS = {"research.google", "blog.google", "www.anthropic.com",
                    "commission.europa.eu", "nvidianews.nvidia.com", "openai.com"}


def load_slate(date):
    if date not in DATES:
        return None
    packet = json.loads(PACKET.read_text(encoding="utf-8"))
    ranks = packet["slates"][date]
    if len(ranks) != 3 or len(set(ranks)) != 3:
        raise ValueError("Retrospective requires three distinct story anchors")
    records = packet["records"]
    milestones = cards()
    selected = []
    for order, rank in enumerate(ranks, 1):
        card, record = milestones[rank], records[str(rank)]
        published = dt.date.fromisoformat(card["date"])
        url = urlsplit(card["source"])
        if (published.year != 2026 or published > dt.date.fromisoformat(date)
                or url.scheme != "https" or url.netloc not in APPROVED_DOMAINS
                or not url.path.strip("/") or len(set(record["facts"])) < 4
                or not record["qualifiers"] or not record["question"] or not record["payoff"]):
            raise ValueError("Retrospective evidence is incomplete")
        summary = f"Retrospective, original event {published.isoformat()}: " + " ".join(record["facts"])
        selected.append({
            "event_key": f"yearend-2026-rank-{rank}", "headline": record["headline"],
            "title": record["headline"], "publisher": record["publisher"],
            "published": card["date"], "published_at": card["date"],
            "source_url": card["source"], "link": card["source"],
            "summary": summary, "facts": record["facts"], "data_points": [],
            "limitations_or_qualifiers": record["qualifiers"],
            "why_it_matters": record["question"], "source_tier": 3, "grounded": True,
            "story_age_hours": None, "retrospective": True, "countdown_rank": rank,
            "rank": order, "story_role": "top_ai_event", "story_tier": "primary",
            "bucket": "grounded_top_ai_event",
            "editorial_case": {
                "new_development": f"Historical milestone of {card['date']}; not new today.",
                "affected_listener": "People evaluating the practical impact of AI in 2026.",
                "why_today": "Year-end retrospective, owner-authorized editorial selection.",
                "distinct_question": record["question"], "practical_payoff": record["payoff"],
            },
        })
    return selected


def is_approved_slate(stories, date):
    """Only exact, dated, source-bound historical records qualify for the exception."""
    expected = load_slate(date)
    if expected is None or len(stories) != len(expected):
        return False
    keys = ("event_key", "headline", "published_at", "source_url", "facts",
            "limitations_or_qualifiers", "grounded", "retrospective", "countdown_rank")
    return all(all(actual.get(k) == original[k] for k in keys)
               for actual, original in zip(stories, expected))


def write_report(stories, date):
    if not is_approved_slate(stories, date):
        raise ValueError("Retrospective slate does not match approved source packet")
    report = {"episode_date": date, "status": "ready_retrospective",
              "basis": "Owner-authorized historical editorial review; actual source dates retained, no current-news claims.",
              "required_air_stories": 3, "validated_candidates": stories,
              "verified_on": "2026-12-29"}
    Path("grounded_research_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
