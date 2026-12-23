"""One canonical spelling per city, so members and events in the same place match.

People type "Bengaluru", "pune " or "Pune, Maharashtra". Older profiles were
stored exactly as typed, so lookups match every known spelling, ignoring case.
"""
import re

_ALIASES: dict[str, tuple[str, ...]] = {
    "Bangalore": ("bengaluru", "bangaluru"),
    "Delhi": ("new delhi", "delhi ncr"),
    "Mumbai": ("bombay",),
    "Chennai": ("madras",),
    "Kolkata": ("calcutta",),
    "Pune": ("poona",),
    "Hyderabad": ("secunderabad",),
    "Gurugram": ("gurgaon",),
    "Kochi": ("cochin",),
}
_CANONICAL = {
    spelling: city
    for city, aliases in _ALIASES.items()
    for spelling in (city.lower(), *aliases)
}


def canonical_city(value: str | None) -> str:
    """'  pune, Maharashtra' -> 'Pune'. Unknown cities are kept, title-cased."""
    name = re.sub(r"\s+", " ", (value or "").split(",")[0]).strip()
    if not name:
        return ""
    return _CANONICAL.get(name.lower()) or (name.title() if name.islower() or name.isupper() else name)


def city_spellings(value: str) -> list[str]:
    city = canonical_city(value)
    return [city.lower(), *_ALIASES.get(city, ())]


def city_query(value: str) -> dict:
    """Mongo condition matching any stored spelling, with or without a state."""
    names = "|".join(re.escape(name) for name in city_spellings(value))
    return {"$regex": rf"^\s*(?:{names})\s*(?:,.*)?$", "$options": "i"}


def mentions_city(text: str, city: str) -> bool:
    return any(
        re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE)
        for name in city_spellings(city)
    )
