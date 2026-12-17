"""Headline sentiment: VADER tuned with a market-news vocabulary."""
from __future__ import annotations

import math
from datetime import datetime, timezone

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

import config

# Words whose meaning in market news differs from everyday English, or that
# VADER doesn't know. Scale roughly -4 .. +4.
FINANCE_LEXICON = {
    # bullish
    "surge": 2.5, "surges": 2.5, "surged": 2.5, "soar": 2.8, "soars": 2.8, "jumps": 2.0,
    "jump": 2.0, "rally": 2.3, "rallies": 2.3, "gains": 1.6, "gain": 1.4, "climbs": 1.6,
    "rises": 1.3, "upgrade": 2.5, "upgrades": 2.5, "upgraded": 2.5, "outperform": 2.2,
    "beats": 2.2, "beat": 1.8, "record": 1.5, "buyback": 2.0, "dividend": 1.3, "bonus": 1.5,
    "order": 0.8, "orders": 0.8, "wins": 1.8, "bags": 1.6, "secures": 1.6, "expansion": 1.3,
    "approval": 1.6, "approves": 1.4, "bullish": 2.8, "breakout": 2.0, "accumulate": 1.5,
    "overweight": 1.8, "inflows": 1.4, "guidance": 0.3, "raises": 1.2, "robust": 2.0,
    "high": 0.5, "multibagger": 2.0, "rebound": 1.8, "recovers": 1.5,
    # bearish
    "plunge": -3.0, "plunges": -3.0, "plunged": -3.0, "slump": -2.6, "slumps": -2.6,
    "crash": -3.2, "tanks": -2.8, "tumbles": -2.6, "slips": -1.5, "falls": -1.5, "fall": -1.3,
    "drops": -1.5, "declines": -1.4, "sheds": -1.4, "downgrade": -2.6, "downgrades": -2.6,
    "downgraded": -2.6, "underperform": -2.2, "underweight": -1.8, "misses": -2.2,
    "miss": -1.8, "probe": -2.2, "penalty": -2.2, "fine": -1.2, "fraud": -3.2,
    "raid": -2.5, "default": -2.8, "pledge": -1.5, "resigns": -1.8, "outflows": -1.4,
    "selloff": -2.5, "sell-off": -2.5, "bearish": -2.8, "weak": -1.8, "pressure": -1.2,
    "low": -0.6, "loss": -2.0, "losses": -2.0, "cut": -1.0, "cuts": -1.0, "sebi notice": -2.0,
    "lawsuit": -2.0, "ban": -2.2, "halt": -1.8, "volatile": -0.8, "concerns": -1.2,
    "lower": -0.8,
}

_analyzer = SentimentIntensityAnalyzer()
_analyzer.lexicon.update(FINANCE_LEXICON)


def score_headline(text: str) -> float:
    """-1 (very bearish) .. +1 (very bullish).

    Blends general tone (VADER) with detected market events (earnings beat,
    downgrade, probe...), which are more reliable when present.
    """
    from core.events import event_score
    tone = _analyzer.polarity_scores(text)["compound"]
    ev = event_score(text)
    if ev == 0:
        return tone
    return max(-1.0, min(1.0, 0.4 * tone + 0.6 * ev / 0.8))


def aggregate(news: list[dict], now: datetime | None = None) -> dict:
    """Time-decayed average sentiment of recent headlines.

    Returns score in [-1, 1], how many headlines counted, and the scored list.
    """
    now = now or datetime.now(timezone.utc)
    scored, num, den = [], 0.0, 0.0
    for item in news:
        age_h = (now - item["published"]).total_seconds() / 3600
        if age_h > config.NEWS_LOOKBACK_HOURS or age_h < -1:
            continue
        s = score_headline(item["title"])
        w = 0.5 ** (max(age_h, 0) / config.NEWS_HALF_LIFE_HOURS)
        # neutral headlines carry little information; damp them
        if abs(s) < 0.05:
            w *= 0.3
        num += s * w
        den += w
        scored.append({**item, "sentiment": s, "age_hours": age_h})
    score = num / den if den else 0.0
    # shrink toward zero when there are few headlines (less evidence)
    n = len(scored)
    score *= n / (n + 2) if n else 0
    return {"score": max(-1.0, min(1.0, score)), "count": n,
            "items": sorted(scored, key=lambda x: x["age_hours"])}


def label(score: float) -> str:
    if score >= 0.15:
        return "Positive"
    if score <= -0.15:
        return "Negative"
    return "Mixed / neutral"
