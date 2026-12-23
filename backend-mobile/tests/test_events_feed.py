from datetime import date

import pytest

from app.core.cities import canonical_city, city_query, mentions_city
from app.services.events_feed import parse_dates, parse_event

TODAY = date(2026, 12, 23)


def sample(**changes):
    return {
        "title": "Pune Startup Networking Evening",
        "date": {"start_date": "Jan 9", "when": "Sat, Jan 9, 6 – 9 PM GMT+5:30"},
        "address": ["The Venue, Baner Road", "Pune, Maharashtra, India"],
        "link": "https://example.com/event",
        "description": "Meet founders and investors.",
        "venue": {"name": "The Venue"},
        **changes,
    }


@pytest.mark.parametrize("typed,expected", [
    ("pune", "Pune"), (" Pune, Maharashtra ", "Pune"), ("Bengaluru", "Bangalore"),
    ("NEW DELHI", "Delhi"), ("nashik", "Nashik"), ("", ""), (None, ""),
])
def test_city_spellings_are_unified(typed, expected):
    assert canonical_city(typed) == expected


def test_city_matching_is_whole_word_and_regex_safe():
    import re
    query = re.compile(city_query("Pune")["$regex"], re.IGNORECASE)
    assert query.match("pune") and query.match("Poona") and query.match("Pune, MH")
    assert not query.match("Punepur")
    assert not re.match(city_query(".*")["$regex"], "Pune")
    assert mentions_city("Whitefield, Bengaluru", "Bangalore")
    assert not mentions_city("Mumbai, Maharashtra", "Pune")


@pytest.mark.parametrize("info,expected", [
    ({"start_date": "Jan 9", "when": "Sat, Jan 9, 6 – 9 PM GMT+5:30"}, (date(2027, 1, 9), date(2027, 1, 9))),
    ({"start_date": "Dec 28", "when": "Dec 28 – 30"}, (date(2026, 12, 28), date(2026, 12, 30))),
    ({"start_date": "Dec 30", "when": "Wed, Dec 30 – Sat, Jan 2"}, (date(2026, 12, 30), date(2027, 1, 2))),
    ({"start_date": "Dec 24", "when": "Dec 24, 10 AM – 5 PM"}, (date(2026, 12, 24), date(2026, 12, 24))),
    ({"start_date": "Dec 24", "when": "Dec 24 – 5 PM"}, (date(2026, 12, 24), date(2026, 12, 24))),
])
def test_dates_without_a_year(info, expected):
    assert parse_dates(info, TODAY) == expected


def test_business_event_in_city_is_kept():
    event = parse_event(sample(), "Pune", TODAY)
    assert event["startDate"] == "2027-01-09" and event["city"] == "Pune" and event["venue"] == "The Venue"


@pytest.mark.parametrize("changes", [
    {"address": ["BKC", "Mumbai, Maharashtra, India"]},
    {"title": "Sunburn Music Night", "description": "Live DJs"},
    {"date": {"start_date": "Dec 1", "when": "Tue, Dec 1"}},
    {"date": {}},
    {"link": "javascript:alert(1)"},
    {"title": ""},
])
def test_irrelevant_or_unsafe_results_are_dropped(changes):
    assert parse_event(sample(**changes), "Pune", TODAY) is None
