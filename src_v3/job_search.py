"""
JobMatch AI v3 — JSearch API Integration
Wraps the JSearch RapidAPI (jsearch.p.rapidapi.com) with:
- Async-friendly (uses httpx with sync fallback)
- In-memory TTL cache (1 hour) to avoid duplicate requests
- Robust error handling and job normalization
- API key protected server-side (never exposed to client)
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

# ── In-memory cache ────────────────────────────────────────────────────────────
_CACHE: Dict[str, Dict[str, Any]] = {}
_CACHE_TTL = 3600  # 1 hour in seconds


class LiveSearchError(RuntimeError):
    """Provider failure, distinct from a successful search with zero results."""


def _cache_key(job_role: str, country_code: str, num_pages: int) -> str:
    raw = f"{job_role}|{country_code}|{num_pages}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _is_cached(key: str) -> bool:
    entry = _CACHE.get(key)
    if not entry:
        return False
    return (time.time() - entry["timestamp"]) < _CACHE_TTL


def _get_cached(key: str) -> List[Dict[str, Any]]:
    return _CACHE[key]["data"]


def _set_cache(key: str, data: List[Dict[str, Any]]) -> None:
    if len(_CACHE) >= 128:
        oldest = min(_CACHE, key=lambda k: _CACHE[k]['timestamp'])
        _CACHE.pop(oldest, None)
    _CACHE[key] = {"data": data, "timestamp": time.time()}


# ── Job normalization ──────────────────────────────────────────────────────────

def _normalize_job(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract and normalize fields from a JSearch API job record."""
    title = raw.get("job_title", "") or ""
    company = raw.get("employer_name", "") or ""
    description = raw.get("job_description", "") or ""
    apply_link = raw.get("job_apply_link", "") or raw.get("job_google_link", "") or "#"
    location_city = raw.get("job_city", "") or ""
    location_country = raw.get("job_country", "") or ""
    location = ", ".join(filter(None, [location_city, location_country])) or raw.get("job_location", "N/A")
    posted_at = raw.get("job_posted_at_datetime_utc", "") or raw.get("job_posted_at", "") or ""

    if not title:
        return None  # Skip records without a title

    return {
        "Title": title,
        "Company": company,
        "Location": location,
        "Description": description,
        "Apply_Link": apply_link,
        "posted_at": posted_at,
        "source": "JSearch / RapidAPI",
    }


# ── Deduplication ──────────────────────────────────────────────────────────────

def _dedup(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove duplicate job listings (same title + company)."""
    seen = set()
    out = []
    for job in jobs:
        key = (job["Title"].lower().strip(), job["Company"].lower().strip())
        if key not in seen:
            seen.add(key)
            out.append(job)
    return out


# ── Main search function ───────────────────────────────────────────────────────

def search_jobs(
    job_role: str,
    api_key: str,
    country_code: str = "eg",
    num_pages: int = 1,
    use_cache: bool = True,
) -> List[Dict[str, Any]]:
    """
    Fetch live job listings from JSearch RapidAPI for the given role and country.

    Args:
        job_role:     Job title / search query (e.g. "Data Scientist")
        api_key:      JSearch RapidAPI key (from server environment variable)
        country_code: ISO country code (default "eg" = Egypt)
        num_pages:    Number of result pages (each ~10 jobs)
        use_cache:    Return cached result if still valid (TTL = 1 hour)

    Returns:
        List of normalized job dicts or empty list on error.
    """
    if not api_key:
        logger.warning("JSearch API key not configured — skipping live search.")
        return []

    key = _cache_key(job_role, country_code, num_pages)
    if use_cache and _is_cached(key):
        logger.debug("Cache hit for: %s / %s", job_role, country_code)
        return _get_cached(key)

    query_text = job_role.strip()
    params = {
        "query": query_text,
        "num_pages": str(num_pages),
        "country": country_code.lower(),
        "date_posted": "all",
    }
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": "jsearch.p.rapidapi.com",
    }

    resp = None
    for url in ["https://jsearch.p.rapidapi.com/search-v2", "https://jsearch.p.rapidapi.com/search"]:
        try:
            r = requests.get(url, headers=headers, params=params, timeout=20)
            if r.status_code == 200:
                resp = r
                break
        except Exception:
            continue

    if resp is None:
        logger.error("JSearch API request failed on all endpoints for query: %s", job_role)
        raise LiveSearchError('Live search provider is unavailable. Check its credential or quota and retry.')

    try:
        result = resp.json()

        data_field = result.get("data", [])
        if isinstance(data_field, dict):
            raw_jobs = data_field.get("jobs", [])
        else:
            raw_jobs = data_field if isinstance(data_field, list) else []

        normalized = [_normalize_job(j) for j in raw_jobs]
        cleaned = [j for j in normalized if j is not None]
        deduped = _dedup(cleaned)

        logger.info(
            "JSearch returned %d jobs for '%s' (%s) -> %d after dedup",
            len(raw_jobs), job_role, country_code, len(deduped)
        )

        _set_cache(key, deduped)
        return deduped

    except requests.exceptions.Timeout:
        logger.error("JSearch API timed out for query: %s", job_role)
        return []
    except requests.exceptions.HTTPError as exc:
        logger.error("JSearch HTTP error %s: %s", exc.response.status_code, exc)
        return []
    except Exception as exc:
        logger.error("JSearch unexpected error: %s", exc)
        raise LiveSearchError('Live search returned an unreadable response. Try again later.') from exc


def search_jobs_multi(
    queries: List[str],
    api_key: str,
    country_code: str = "eg",
) -> List[Dict[str, Any]]:
    """
    Run multiple search queries and merge results (deduped).
    Used to cover multiple predicted career domains.
    """
    all_jobs: List[Dict[str, Any]] = []
    seen_keys = set()

    for query in queries[:3]:  # Limit to 3 queries to respect rate limits
        jobs = search_jobs(query, api_key, country_code=country_code)
        for job in jobs:
            k = (job["Title"].lower().strip(), job["Company"].lower().strip())
            if k not in seen_keys:
                seen_keys.add(k)
                all_jobs.append(job)

    return all_jobs
