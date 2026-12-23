"""Upcoming business events in a member's city."""
from datetime import date, datetime, timezone
from typing import Annotated, Any

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo.errors import DuplicateKeyError

from app.api.deps import get_current_user_id
from app.api.v1.admission_review import _admin_id
from app.core.cities import canonical_city, city_query
from app.core.config import get_settings
from app.core.constants import CITIES
from app.core.exceptions import AppError
from app.db.connection import get_db
from app.services.events_feed import event_key, refresh_city, today_in_india

router = APIRouter(prefix="/events", tags=["events"])


class NewEvent(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    city: str = Field(min_length=2, max_length=120)
    start_date: date = Field(alias="startDate")
    end_date: date | None = Field(default=None, alias="endDate")
    when_text: str = Field(default="", alias="whenText", max_length=120)
    venue: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=1000)
    url: str = Field(max_length=2000)
    model_config = {"populate_by_name": True}

    @field_validator("url")
    @classmethod
    def require_https(cls, value: str) -> str:
        if not value.strip().lower().startswith("https://"):
            raise ValueError("Event link must start with https://")
        return value.strip()

    @model_validator(mode="after")
    def check_dates(self) -> "NewEvent":
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("End date cannot be before the start date")
        if (self.end_date or self.start_date) < today_in_india():
            raise ValueError("Event date is in the past")
        return self


def _public(event: dict[str, Any]) -> dict[str, Any]:
    fields = ("title", "description", "startDate", "endDate", "whenText", "city",
              "venue", "address", "url", "imageUrl", "source")
    return {"id": str(event["_id"]), **{key: event.get(key) for key in fields}}


@router.get("")
async def list_events(
    background: BackgroundTasks,
    user_id: Annotated[str, Depends(get_current_user_id)],
    city: Annotated[str | None, Query(max_length=120)] = None,
) -> dict[str, Any]:
    db = get_db()
    member = await db.users.find_one({"_id": ObjectId(user_id)}, {"city": 1})
    home = canonical_city((member or {}).get("city"))
    selected = canonical_city(city) or home
    if not selected:
        return {"city": "", "events": []}

    async def upcoming() -> list[dict[str, Any]]:
        return await db.events.find({
            "city": city_query(selected), "hidden": {"$ne": True},
            "endDate": {"$gte": today_in_india().isoformat()},
        }).sort([("startDate", 1), ("title", 1)]).to_list(length=100)

    events = await upcoming()
    # Searches cost money, so an arbitrary ?city= cannot trigger one.
    if selected in CITIES or selected == home:
        if events:
            background.add_task(refresh_city, selected)
        else:
            await refresh_city(selected)
            events = await upcoming()
    return {"city": selected, "events": [_public(event) for event in events]}


@router.post("", status_code=201)
async def add_event(payload: NewEvent, user_id: Annotated[str, Depends(get_current_user_id)]) -> dict[str, Any]:
    await _admin_id(user_id)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    city, start = canonical_city(payload.city), payload.start_date.isoformat()
    event = {
        "sourceKey": event_key(payload.title, start, city), "source": "bsquare",
        "title": payload.title.strip(), "description": payload.description.strip(),
        "startDate": start, "endDate": (payload.end_date or payload.start_date).isoformat(),
        "whenText": payload.when_text.strip(), "city": city, "venue": payload.venue.strip(),
        "address": "", "url": payload.url, "imageUrl": None, "hidden": False,
        "createdBy": user_id, "createdAt": now, "updatedAt": now,
    }
    try:
        await get_db().events.insert_one(event)
    except DuplicateKeyError as exc:
        raise AppError("This event is already listed", 409) from exc
    return _public(event)


@router.delete("/{event_id}")
async def hide_event(event_id: str, user_id: Annotated[str, Depends(get_current_user_id)]) -> dict[str, str]:
    """Hide rather than delete, so the next import does not bring it back."""
    await _admin_id(user_id)
    if not ObjectId.is_valid(event_id):
        raise AppError("Event not found", 404)
    result = await get_db().events.update_one({"_id": ObjectId(event_id)}, {"$set": {"hidden": True}})
    if not result.matched_count:
        raise AppError("Event not found", 404)
    return {"status": "removed"}
