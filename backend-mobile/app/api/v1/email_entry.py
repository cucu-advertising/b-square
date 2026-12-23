"""One "Continue with email" door for both members and new applicants.

Previously a newcomer who chose email sign-in was told a code was on its way
although none was ever sent. Here every address gets a code, and what happens
next is decided only after the person proves they own the mailbox. That also
means the request step never reveals who is a member.
"""
from datetime import datetime, timedelta, timezone
import hmac
import secrets

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.api.deps import get_auth_service
from app.api.v1.email_code import _consume_rate_limit
from app.api.v1.signup_email import digest
from app.core.exceptions import AppError
from app.db.connection import get_db
from app.services.admission import can_apply_with
from app.services.auth_service import AuthService, serialize_user
from app.services.email_service import send_entry_code_email

router = APIRouter(prefix="/auth/email", tags=["auth"])
CODE_TTL = timedelta(minutes=10)
TICKET_TTL = timedelta(minutes=60)
COOLDOWN = timedelta(seconds=60)
MAX_ATTEMPTS = 5


class StartEmail(BaseModel):
    email: EmailStr


class VerifyEmail(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/start")
async def start_email(payload: StartEmail, request: Request) -> dict[str, str]:
    email = str(payload.email).strip().lower()
    now = _now()
    ip = request.client.host if request.client else "unknown"
    if (not await _consume_rate_limit("entry-ip:" + digest("", "ip", ip), 60, now)
            or not await _consume_rate_limit("entry-email:" + digest(email, "limit", ""), 8, now)):
        raise AppError("Too many codes requested. Please try again in an hour.", 429)

    codes = get_db().email_entry_codes
    code = f"{secrets.randbelow(1_000_000):06d}"
    record = {"digest": digest(email, "entry", code), "expiresAt": now + CODE_TTL, "lastSentAt": now, "attempts": 0}
    try:
        await codes.update_one(
            {"_id": email, "lastSentAt": {"$lte": now - COOLDOWN}}, {"$set": record}, upsert=True)
    except DuplicateKeyError as exc:  # A code was sent under a minute ago.
        raise AppError("We just sent you a code. Check your inbox, or wait a minute to resend.", 429) from exc
    if not await send_entry_code_email(to_email=email, code=code):
        await codes.delete_one({"_id": email, "digest": record["digest"]})
        raise AppError("We couldn't send the email. Please try again, or continue with LinkedIn.", 503)
    return {"message": "Code sent"}


@router.post("/verify")
async def verify_email(payload: VerifyEmail, auth_service: AuthService = Depends(get_auth_service)) -> dict:
    email = str(payload.email).strip().lower()
    codes = get_db().email_entry_codes
    record = await codes.find_one_and_update(
        {"_id": email, "expiresAt": {"$gt": _now()}, "attempts": {"$lt": MAX_ATTEMPTS}},
        {"$inc": {"attempts": 1}}, return_document=ReturnDocument.AFTER,
    )
    error = "That code is wrong or has expired. Check it, or request a new one."
    if not record or not hmac.compare_digest(record["digest"], digest(email, "entry", payload.code)):
        raise AppError(error, 401)
    used = await codes.delete_one({"_id": email, "digest": record["digest"], "attempts": record["attempts"]})
    if used.deleted_count != 1:
        raise AppError(error, 401)

    user = await auth_service.users.find_by_email(email)
    if user:
        if "pending" in (user.get("membershipStatus"), user.get("verificationStatus")):
            return {"status": "pending"}
        tokens = await auth_service._issue_tokens(user)  # Refuses rejected and blocked accounts.
        return {"status": "signed_in", "user": serialize_user(user).model_dump(by_alias=True),
                **tokens.model_dump(by_alias=True)}
    if not can_apply_with(email):
        raise AppError("Please use your company email, or continue with LinkedIn.", 422)
    ticket = secrets.token_urlsafe(32)
    await get_db().signup_email_tickets.update_one(
        {"_id": email},
        {"$set": {"digest": digest(email, "ticket", ticket), "expiresAt": _now() + TICKET_TTL}},
        upsert=True,
    )
    return {"status": "new", "verificationToken": ticket}
