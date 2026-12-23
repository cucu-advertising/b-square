from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_connection_service, get_current_user_id
from app.db.connection import get_db
from app.services.connection_service import ConnectionService

router = APIRouter(prefix="/notifications", tags=["notifications"])


class PushToken(BaseModel):
    token: str = Field(pattern=r"^Expo(nent)?PushToken\[[\w-]{1,200}\]$")


@router.put("/push-token")
async def save_push_token(
    payload: PushToken, user_id: Annotated[str, Depends(get_current_user_id)]
) -> dict[str, str]:
    # Keyed by phone: signing in as someone else moves the phone to that member.
    await get_db().push_tokens.update_one(
        {"_id": payload.token}, {"$set": {"userId": user_id, "updatedAt": datetime.utcnow()}}, upsert=True)
    return {"message": "Notifications on"}


@router.delete("/push-token")
async def remove_push_token(
    payload: PushToken, user_id: Annotated[str, Depends(get_current_user_id)]
) -> dict[str, str]:
    await get_db().push_tokens.delete_one({"_id": payload.token, "userId": user_id})
    return {"message": "Notifications off"}


@router.get("")
async def list_notifications(
    user_id: Annotated[str, Depends(get_current_user_id)],
    service: Annotated[ConnectionService, Depends(get_connection_service)],
) -> list[dict[str, Any]]:
    return await service.list_notifications(user_id)


@router.get("/unread-count")
async def unread_notification_count(
    user_id: Annotated[str, Depends(get_current_user_id)],
    service: Annotated[ConnectionService, Depends(get_connection_service)],
) -> dict[str, int]:
    return await service.unread_count(user_id)


@router.put("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    user_id: Annotated[str, Depends(get_current_user_id)],
    service: Annotated[ConnectionService, Depends(get_connection_service)],
) -> dict[str, str]:
    return await service.mark_notification_read(user_id, notification_id)


@router.put("/read-all")
async def mark_all_notifications_read(
    user_id: Annotated[str, Depends(get_current_user_id)],
    service: Annotated[ConnectionService, Depends(get_connection_service)],
) -> dict[str, str]:
    return await service.mark_all_notifications_read(user_id)
