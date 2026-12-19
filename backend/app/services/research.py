"""Live reference research service for syllabus topics and on-screen lesson content.

Queries public reference APIs (Wikipedia) via httpx to obtain verified, real source URLs
and concise background summaries. Never fabricates URLs on failure or offline mode.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return _HTML_TAG_RE.sub("", text).strip()


def search_reference_sources(queries: list[str], limit_per_query: int = 2) -> list[dict[str, str]]:
    """Look up real reference URLs and snippets for a list of academic topic queries."""
    results: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    cleaned_queries = [q.strip() for q in queries if q and q.strip()][:5]
    if not cleaned_queries:
        return results

    try:
        with httpx.Client(
            timeout=4.0,
            headers={"User-Agent": "EduInsightAI/0.1 (academic-curriculum-research)"},
        ) as client:
            for query in cleaned_queries:
                try:
                    resp = client.get(
                        WIKIPEDIA_API_URL,
                        params={
                            "action": "query",
                            "list": "search",
                            "srsearch": query,
                            "srlimit": limit_per_query,
                            "format": "json",
                        },
                    )
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    hits = data.get("query", {}).get("search", [])
                    for hit in hits:
                        title = str(hit.get("title", "")).strip()
                        if not title:
                            continue
                        url = f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
                        if url in seen_urls:
                            continue
                        seen_urls.add(url)
                        results.append(
                            {
                                "query": query,
                                "title": title,
                                "snippet": _strip_html(str(hit.get("snippet", ""))),
                                "url": url,
                            }
                        )
                except Exception:
                    continue
    except Exception:
        return results

    return results
