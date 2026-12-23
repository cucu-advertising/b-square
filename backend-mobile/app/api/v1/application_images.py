"""Let an applicant add their photo and logo straight after applying.

Applicants have no session until they are approved, so submitting returns a
short-lived token that can do exactly one thing: set the images on that
still-pending application.
"""
from datetime import datetime, timedelta, timezone
import secrets
from typing import Annotated

from bson import ObjectId
from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import get_auth_service
from app.api.v1.signup_email import digest
from app.core.exceptions import AppError
from app.db.connection import get_db
from app.services.auth_service import AuthService
from app.services.upload_service import save_image

router = APIRouter(prefix="/auth/application", tags=["auth"])
_TTL = timedelta(minutes=60)
_MAX_UPLOADS = 10


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def issue_image_token(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    await get_db().application_image_tickets.insert_one({
        "_id": digest("", "application-images", token), "userId": user_id, "uploads": 0, "expiresAt": _now() + _TTL,
    })
    return token


@router.post("/images")
async def upload_application_images(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    uploadToken: Annotated[str, Form(min_length=24, max_length=300)],
    profilePhoto: UploadFile | None = File(default=None),
    companyLogo: UploadFile | None = File(default=None),
) -> dict[str, str | None]:
    ticket = await get_db().application_image_tickets.find_one_and_update(
        {"_id": digest("", "application-images", uploadToken), "expiresAt": {"$gt": _now()},
         "uploads": {"$lt": _MAX_UPLOADS}},
        {"$inc": {"uploads": 1}},
    )
    pending = ticket and await get_db().users.find_one(
        {"_id": ObjectId(ticket["userId"]), "membershipStatus": "pending"}, {"_id": 1})
    if not pending:
        raise AppError("Photo upload has expired. You can add photos from your profile once approved.", 401)
    photo = await save_image(profilePhoto, "profiles") if profilePhoto else None
    logo = await save_image(companyLogo, "logos") if companyLogo else None
    user = await auth_service.update_images(ticket["userId"], profile_photo=photo, company_logo=logo)
    return {"profilePhoto": user.profile_photo, "companyLogo": user.company_logo}
