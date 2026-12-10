from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
import httpx

TECH_KEYWORDS = {
    "ai",
    "llm",
    "gpt",
    "gemini",
    "claude",
    "gpu",
    "nvidia",
    "agent",
    "agents",
    "open source",
    "model",
    "benchmark",
    "video",
    "python",
    "rust",
    "docker",
    "api",
}


def score_and_triage_item(
    *,
    title: str,
    summary: str,
    published_at: datetime | None,
    engagement: int = 0,
    seen_urls: set[str] | None = None,
    url: str = "",
) -> tuple[int, str, str | None, dict[str, Any]]:
    """Score a scraped trend item (0-100) and return (score, status, drop_reason, metrics)."""
    now = datetime.now(timezone.utc)
    age_hours: float | None = None
    if published_at is not None:
        pub = published_at if published_at.tzinfo else published_at.replace(tzinfo=timezone.utc)
        age_hours = max(0.0, (now - pub).total_seconds() / 3600.0)

    text_blob = f"{title} {summary}".lower()
    keyword_hits = [kw for kw in TECH_KEYWORDS if kw in text_blob]

    freshness_pts = 35 if (age_hours is None or age_hours <= 24) else (20 if age_hours <= 48 else 0)
    engagement_pts = min(35, engagement // 10) if engagement > 0 else 15
    relevance_pts = min(30, len(keyword_hits) * 10)
    score = min(100, freshness_pts + engagement_pts + relevance_pts)

    metrics = {
        "engagement": engagement,
        "age_hours": round(age_hours, 1) if age_hours is not None else None,
        "keyword_hits": keyword_hits,
    }

    if seen_urls is not None and url in seen_urls:
        return score, "dropped", "Duplicate URL already scraped", metrics
    if age_hours is not None and age_hours > 48:
        return score, "dropped", f"Stale ({round(age_hours, 1)}h > 48h Delta-Proof window)", metrics
    if score < 55:
        reasons: list[str] = []
        if not keyword_hits:
            reasons.append("0 AI/tech keyword matches")
        if engagement < 50:
            reasons.append(f"low engagement ({engagement})")
        if age_hours is not None and age_hours > 24:
            reasons.append(f"aging ({round(age_hours, 1)}h old)")
        reason_detail = ", ".join(reasons) if reasons else "low overall relevance"
        return score, "dropped", f"Score {score}/100 below 55 threshold ({reason_detail})", metrics

    return score, "shortlisted", None, metrics


def _parse_date(raw: Any) -> datetime | None:
    if not raw:
        return None
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(raw, tz=timezone.utc)
    try:
        dt = parsedate_to_datetime(str(raw))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None


async def fetch_connector_raw_items(connector_type: str, endpoint_url: str, config: dict) -> list[dict[str, Any]]:
    """Fetch raw items from a configured connector endpoint."""
    limit = int(config.get("limit", 12))
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        if connector_type in ("rss", "google_trends"):
            resp = await client.get(endpoint_url)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.text)
            items = []
            for entry in parsed.entries[:limit]:
                items.append(
                    {
                        "title": entry.get("title", "Untitled"),
                        "url": entry.get("link", endpoint_url),
                        "summary": entry.get("summary", "")[:500],
                        "published_at": _parse_date(entry.get("published") or entry.get("updated")),
                        "engagement": 100,
                    }
                )
            return items

        if connector_type == "hacker_news":
            resp = await client.get(endpoint_url)
            resp.raise_for_status()
            story_ids = resp.json()[:limit]
            items = []
            for sid in story_ids:
                item_resp = await client.get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json")
                if item_resp.status_code != 200:
                    continue
                data = item_resp.json() or {}
                if not data.get("title"):
                    continue
                items.append(
                    {
                        "title": data["title"],
                        "url": data.get("url") or f"https://news.ycombinator.com/item?id={sid}",
                        "summary": f"HN score: {data.get('score', 0)}, comments: {data.get('descendants', 0)}",
                        "published_at": _parse_date(data.get("time")),
                        "engagement": int(data.get("score", 0)) + int(data.get("descendants", 0)),
                    }
                )
            return items

        if connector_type == "github_trending":
            resp = await client.get(endpoint_url, headers={"Accept": "application/vnd.github+json"})
            resp.raise_for_status()
            repos = resp.json().get("items", [])[:limit]
            return [
                {
                    "title": r.get("full_name", "repo"),
                    "url": r.get("html_url", endpoint_url),
                    "summary": (r.get("description") or "")[:500],
                    "published_at": _parse_date(r.get("pushed_at")),
                    "engagement": int(r.get("stargazers_count", 0)) // 20,
                }
                for r in repos
            ]

        if connector_type == "reddit":
            resp = await client.get(endpoint_url, headers={"User-Agent": "DirectorSahabStudio/1.0"})
            resp.raise_for_status()
            children = resp.json().get("data", {}).get("children", [])[:limit]
            return [
                {
                    "title": c["data"].get("title", "Reddit post"),
                    "url": c["data"].get("url") or f"https://reddit.com{c['data'].get('permalink', '')}",
                    "summary": (c["data"].get("selftext") or "")[:500],
                    "published_at": _parse_date(c["data"].get("created_utc")),
                    "engagement": int(c["data"].get("score", 0)),
                }
                for c in children
                if "data" in c
            ]

        # webhook / custom JSON list
        resp = await client.get(endpoint_url)
        resp.raise_for_status()
        payload = resp.json()
        raw_list = payload if isinstance(payload, list) else payload.get("items", [])
        return [
            {
                "title": str(x.get("title", "Webhook item")),
                "url": str(x.get("url", endpoint_url)),
                "summary": str(x.get("summary", ""))[:500],
                "published_at": _parse_date(x.get("published_at")),
                "engagement": int(x.get("engagement", 100)),
            }
            for x in raw_list[:limit]
        ]
