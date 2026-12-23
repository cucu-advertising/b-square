"""Business events near a member, imported from Google Events through SerpApi.

Event sites such as Eventbrite no longer offer a public "search by city" API,
so one search provider covers them all. Every search costs credit: each city is
refreshed at most once per EVENTS_REFRESH_HOURS and EVENTS_DAILY_SEARCH_LIMIT
caps the total for a day. Results are stored, so members never wait on, or pay
for, repeat searches. Without an API key only team-added events are shown.
"""
from datetime import date, datetime, timedelta, timezone
import hashlib
import logging
import re
from typing import Any

import httpx
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core.cities import canonical_city, mentions_city
from app.core.config import get_settings
from app.db.connection import get_db

logger = logging.getLogger(__name__)
_SEARCH_URL = "https://serpapi.com/search.json"
_QUERIES = ("business networking events in {city}, India", "startup and trade expo events in {city}, India")
_RETRY_AFTER = timedelta(hours=1)
_IST = timezone(timedelta(hours=5, minutes=30))

_BUSINESS = re.compile(
    r"\b(?:business|b2b|start-?ups?|entrepreneur\w*|founders?|network(?:ing)?|conference|conclave|"
    r"summit|expo|exhibition|trade|industr(?:y|ial)|msmes?|smes?|invest(?:or|ors|ment|ing)?|venture|"
    r"pitch|leadership|ceos?|corporate|marketing|sales|finance|fintech|commerce|export|import|"
    r"manufacturing|real estate|franchise|technology|tech|saas|ai|workshop|seminar|meetup)\b",
    re.IGNORECASE,
)
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_DAY = re.compile(
    r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\b(?!:)"
    r"(?:\s*[–—-]\s*(\d{1,2})\b(?!:|\s*[ap]\.?m))?",
    re.IGNORECASE,
)


def today_in_india() -> date:
    return datetime.now(_IST).date()


def _nearest_date(month: int, day: int, today: date) -> date | None:
    """The provider omits the year. Pick the one that is current or upcoming."""
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if candidate >= today - timedelta(days=60):
            return candidate
    return None


def parse_dates(info: dict[str, Any], today: date) -> tuple[date, date] | None:
    found: list[tuple[int, int]] = []
    for text in (info.get("start_date"), info.get("when")):
        for month, first, last in _DAY.findall(str(text or "")):
            number = _MONTHS[month.lower()]
            found.append((number, int(first)))
            if last:
                found.append((number, int(last)))
    if not found:
        return None
    start = _nearest_date(*found[0], today)
    end = _nearest_date(*found[-1], today)
    if start is None or end is None:
        return None
    return (start, end) if end >= start else (start, start)


def _https(value: Any) -> str | None:
    text = str(value or "").strip()
    return text[:2000] if text.lower().startswith("https://") else None


def event_key(title: str, start: str, city: str) -> str:
    plain = re.sub(r"\W+", " ", title).strip().lower()
    return hashlib.sha256(f"{plain}|{start}|{city}".encode()).hexdigest()


def parse_event(raw: dict[str, Any], city: str, today: date) -> dict[str, Any] | None:
    """Return a storable event, or None unless it is an upcoming business event in `city`."""
    title = str(raw.get("title") or "").strip()[:200]
    link = _https(raw.get("link"))
    dates = parse_dates(raw.get("date") or {}, today)
    if not title or not link or dates is None or dates[1] < today:
        return None
    address = raw.get("address") or []
    if isinstance(address, str):
        address = [address]
    address_text = ", ".join(str(part).strip() for part in address if part)[:300]
    if not mentions_city(address_text, city):
        return None
    description = str(raw.get("description") or "").strip()[:1000]
    if not _BUSINESS.search(f"{title} {description}"):
        return None
    start = dates[0].isoformat()
    return {
        "sourceKey": event_key(title, start, city),
        "source": "google_events",
        "title": title,
        "description": description,
        "startDate": start,
        "endDate": dates[1].isoformat(),
        "whenText": str((raw.get("date") or {}).get("when") or "").strip()[:120],
        "city": city,
        "venue": str((raw.get("venue") or {}).get("name") or "").strip()[:200],
        "address": address_text,
        "url": link,
        "imageUrl": _https(raw.get("image")) or _https(raw.get("thumbnail")),
    }


async def _search(client: httpx.AsyncClient, query: str) -> list[dict[str, Any]]:
    response = await client.get(_SEARCH_URL, params={
        "engine": "google_events", "q": query, "hl": "en", "gl": "in",
        "api_key": get_settings().serpapi_api_key,
    })
    response.raise_for_status()
    results = response.json().get("events_results")
    return [item for item in results if isinstance(item, dict)] if isinstance(results, list) else []


async def _claim(city: str, now: datetime) -> bool:
    """Atomically win the right to refresh a city, so parallel opens search once."""
    try:
        won = await get_db().event_feeds.find_one_and_update(
            {"_id": f"city:{city}", "nextRefreshAt": {"$lte": now}},
            {"$set": {"nextRefreshAt": now + _RETRY_AFTER}},
            upsert=True, return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:  # The feed exists and is still fresh.
        return False
    return won is not None


async def _within_daily_limit(now: datetime) -> bool:
    usage = await get_db().event_feeds.find_one_and_update(
        {"_id": f"usage:{now.date().isoformat()}"},
        {"$inc": {"searches": len(_QUERIES)}, "$set": {"expiresAt": now + timedelta(days=3)}},
        upsert=True, return_document=ReturnDocument.AFTER,
    )
    return usage["searches"] <= get_settings().events_daily_search_limit


async def refresh_city(city: str) -> None:
    """Import events if this city is due. Never raises: stored events still show."""
    settings = get_settings()
    city = canonical_city(city)
    if not settings.serpapi_api_key or not city:
        return
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not await _claim(city, now) or not await _within_daily_limit(now):
        return
    today = today_in_india()
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            raw = [item for query in _QUERIES for item in await _search(client, query.format(city=city))]
        for item in raw:
            event = parse_event(item, city, today)
            if event is None:
                continue
            # "hidden" is never overwritten, so an event the team removed stays removed.
            await get_db().events.update_one(
                {"sourceKey": event["sourceKey"]},
                {"$set": {**event, "updatedAt": now}, "$setOnInsert": {"createdAt": now, "hidden": False}},
                upsert=True,
            )
    except Exception as exc:
        # The exception text can contain the request URL, which holds the API key.
        logger.warning("Event refresh failed for %s: %s", city, type(exc).__name__)
        return
    await get_db().event_feeds.update_one(
        {"_id": f"city:{city}"},
        {"$set": {"nextRefreshAt": now + timedelta(hours=settings.events_refresh_hours)}},
    )
