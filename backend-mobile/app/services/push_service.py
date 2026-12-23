"""Phone notifications through Expo's push service (FCM on Android, APNs on iOS)."""
from datetime import datetime, timedelta
import logging
from typing import Any

import httpx

from app.core.config import get_settings
from app.db.connection import get_db

logger = logging.getLogger(__name__)
_PUSH_URL = "https://exp.host/--/api/v2/push/send"
_REPEAT_WINDOW = timedelta(hours=24)


async def send_push(user_id: str, *, title: str, body: str, data: dict[str, Any]) -> None:
    """Notify every phone the member is signed in on. Never raises."""
    try:
        tokens = [row["_id"] async for row in get_db().push_tokens.find({"userId": user_id}).limit(20)]
        if not tokens:
            return
        access_token = get_settings().expo_access_token
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                _PUSH_URL,
                headers={"Authorization": f"Bearer {access_token}"} if access_token else {},
                json=[{"to": token, "title": title, "body": body, "data": data, "sound": "default",
                       "priority": "high", "channelId": "connections"} for token in tokens],
            )
            response.raise_for_status()
        for token, ticket in zip(tokens, response.json().get("data") or []):
            if ticket.get("status") != "error":
                continue
            reason = (ticket.get("details") or {}).get("error")
            if reason == "DeviceNotRegistered":  # The app was uninstalled.
                await get_db().push_tokens.delete_one({"_id": token})
            else:
                logger.warning("Push was not accepted: %s", reason)
    except Exception as exc:
        logger.warning("Push failed: %s", type(exc).__name__)


async def push_connection_request(from_user_id: str, to_user_id: str, body: str) -> None:
    """At most one a day per pair, so cancelling and re-sending cannot spam a phone."""
    recent = await get_db().notifications.count_documents({
        "userId": to_user_id, "fromUserId": from_user_id, "type": "connection_request",
        "createdAt": {"$gte": datetime.utcnow() - _REPEAT_WINDOW},
    })
    if recent <= 1:  # The request being announced is already recorded.
        await send_push(to_user_id, title="New connection request", body=body,
                        data={"type": "connection_request"})
