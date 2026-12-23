from __future__ import annotations

from datetime import datetime, timezone

import requests

from app.config import get_settings


def search_web(query: str, max_results: int = 5) -> dict:
    """Search the web through Tavily when configured. Never invents results."""
    api_key = get_settings().tavily_api_key
    retrieved_at = datetime.now(timezone.utc).isoformat()
    if get_settings().resolved_llm_provider == "demo" and get_settings().demo_mode:
        return {
            "available": False,
            "provider": "demo",
            "retrieved_at": retrieved_at,
            "message": "Live web research is disabled in demo mode. No sources were fetched or invented.",
            "results": [],
        }
    if not api_key:
        return {
            "available": False,
            "provider": "tavily",
            "retrieved_at": retrieved_at,
            "message": "Web research is not connected. Add RESOLVEFLOW_TAVILY_API_KEY to enable live web search.",
            "results": [],
        }
    response = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "search_depth": "advanced",
            "max_results": max_results,
            "include_answer": False,
        },
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    results = []
    seen: set[str] = set()
    for item in payload.get("results", []):
        url = item.get("url") or ""
        if not url or url in seen:
            continue
        seen.add(url)
        results.append(
            {
                "title": item.get("title") or "",
                "url": url,
                "content": (item.get("content") or "")[:1200],
                "score": item.get("score"),
                "retrieved_at": retrieved_at,
            }
        )
    return {"available": True, "provider": "tavily", "retrieved_at": retrieved_at, "results": results, "message": ""}
