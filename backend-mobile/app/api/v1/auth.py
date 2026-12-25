from html import escape
import secrets
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo.errors import DuplicateKeyError
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api.deps import get_auth_service, get_current_user_id
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models.user import new_user_document
from app.services.admission import can_apply_with
from app.schemas.auth import (
    AppleExchangeRequest,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    LinkedInExchangeRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import apple_oauth, linkedin_oauth
from app.services.auth_service import AuthService
from app.db.connection import get_db
from app.api.v1.application_images import issue_image_token
from app.api.v1.signup_email import digest as signup_digest
from app.core.cities import canonical_city
from app.services.email_service import notify_reviewers

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
async def register(
    payload: RegisterRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict:
    # Old unrestricted endpoint cannot bypass email OTP and founder review.
    raise AppError("Verify your company email with a signup code first", 403)


class VerifiedRegisterRequest(RegisterRequest):
    verification_token: str = Field(alias="verificationToken", min_length=32, max_length=256)


class LegacyVerifiedRegisterRequest(BaseModel):
    """Old mobile signup client: email OTP followed by LinkedIn URL (NOT OAuth).

    The legacy client cannot provide an independently checked founder role.
    Store its verified-email application as unverified and pending manual review.
    No tokens are returned until that review has approved the member.
    """
    name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    business_name: str = Field(alias="businessName", min_length=2, max_length=150)
    city: str = Field(min_length=2, max_length=120)
    industry: str = ""
    linkedin_url: str = Field(alias="linkedinUrl", min_length=10, max_length=300)
    verification_type: Literal["linkedin"] = Field(alias="verificationType")
    verification_token: str = Field(alias="verificationToken", min_length=32, max_length=256)

    model_config = {"populate_by_name": True, "extra": "forbid"}

    @field_validator("email")
    @classmethod
    def require_company_email(cls, value: str) -> str:
        if not can_apply_with(str(value)):
            raise ValueError("A company email is required")
        return value

    @field_validator("linkedin_url")
    @classmethod
    def require_profile_link(cls, value: str) -> str:
        if "linkedin.com/in/" not in value.lower():
            raise ValueError("A LinkedIn profile URL is required")
        return value


@router.post("/register-verified")
async def register_verified(
    payload: VerifiedRegisterRequest | LegacyVerifiedRegisterRequest,
    background: BackgroundTasks,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict:
    """Require one-use email verification; do not grant access pre-approval."""
    if isinstance(payload, VerifiedRegisterRequest) and payload.verification_type != "work_email":
        raise AppError("Company email OTP can only register a work-email applicant", 422)
    email = str(payload.email).strip().lower()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    token_digest = signup_digest(email, "ticket", payload.verification_token)
    ticket = await get_db().signup_email_tickets.find_one_and_delete({
        "_id": email, "digest": token_digest, "expiresAt": {"$gt": now}
    })
    if ticket is None:
        raise AppError("Please verify your email again to continue registration", 401)

    if isinstance(payload, LegacyVerifiedRegisterRequest):
        if await auth_service.users.find_by_email(email):
            raise AppError("An account with this email already exists", 409)
        parts = payload.name.strip().split(None, 1)
        unverified_role = "Legacy applicant - founder role not supplied"
        document = new_user_document(
            firstName=parts[0], lastName=parts[1] if len(parts) > 1 else "",
            email=email, passwordHash=hash_password(payload.password),
            businessName=payload.business_name.strip(),
            companyName=payload.business_name.strip(),
            city=canonical_city(payload.city), industry=payload.industry.strip(),
            linkedinUrl=payload.linkedin_url.strip(),
            verificationType="legacy_email_otp",
            verificationStatus="pending", membershipStatus="pending",
            role=unverified_role, roleTitle=unverified_role,
            founderName=payload.name.strip(),
            emailVerifiedAt=now,
        )
        try:
            await auth_service.users.create(document)
        except DuplicateKeyError as exc:
            raise AppError("An account with this email already exists", 409) from exc
    else:
        await auth_service.register(RegisterRequest.model_validate(payload.model_dump(by_alias=True)))
    applicant = await auth_service.users.find_by_email(email)
    background.add_task(notify_reviewers, applicant)
    return {"status": "pending", "imageUploadToken": await issue_image_token(str(applicant["_id"])),
            "message": "Email verified. Founder eligibility is awaiting review."}


@router.post("/login")
async def login(
    payload: LoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict:
    user, tokens = await auth_service.login(payload)
    return {"user": user.model_dump(by_alias=True), **tokens.model_dump(by_alias=True)}


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    return await auth_service.refresh(payload.refresh_token)


@router.post("/logout", status_code=204)
async def logout(
    payload: RefreshRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> None:
    await auth_service.logout(payload.refresh_token)


@router.get("/me", response_model=UserResponse)
async def me(
    user_id: Annotated[str, Depends(get_current_user_id)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserResponse:
    return await auth_service.get_me(user_id)


@router.delete("/me")
async def delete_account(
    payload: DeleteAccountRequest,
    user_id: Annotated[str, Depends(get_current_user_id)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict[str, str]:
    await auth_service.delete_account(user_id, payload.password)
    return {"message": "Account deleted"}


_ACCOUNT_DELETION_PAGE = """
<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Delete your B Square account</title>
  <style>
    body { font-family: -apple-system, sans-serif; background: #0B1020; color: #fff;
           display: flex; align-items: center; justify-content: center; min-height: 100vh;
           margin: 0; padding: 24px; box-sizing: border-box; }
    .card { background: #151B33; padding: 32px; border-radius: 16px; width: 100%; max-width: 420px; }
    h2 { margin-top: 0; }
    p { line-height: 1.5; color: #d0d3e0; }
    ol { color: #d0d3e0; line-height: 1.6; padding-left: 20px; }
    a { color: #a78bfa; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Delete your account</h2>
    <p>You can delete your B Square account and all associated data (profile,
    messages, connections) at any time, in one of two ways:</p>
    <p><strong>In the app:</strong></p>
    <ol>
      <li>Open B Square and sign in</li>
      <li>Go to your Profile tab</li>
      <li>Tap "Delete account" and confirm</li>
    </ol>
    <p><strong>Without the app:</strong> email
    <a href="mailto:bsquare@gmail.com">bsquare@gmail.com</a>
    from your registered email address with the subject "Delete my account",
    and we'll delete your account and associated data within 30 days.</p>
    <p>Deleting your account permanently removes your profile, messages,
    connections, and other account data. This cannot be undone.</p>
  </div>
</body>
</html>
"""


@router.get("/account-deletion", response_class=HTMLResponse)
async def account_deletion_info() -> HTMLResponse:
    return HTMLResponse(_ACCOUNT_DELETION_PAGE)


@router.get("/linkedin/authorize-url")
async def linkedin_authorize_url() -> dict:
    raise AppError("Use the secure /api/v1/auth/linkedin/start endpoint", 410)


@router.get("/linkedin/callback")
async def linkedin_callback(code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    """LinkedIn redirects here after the user approves/denies access.

    We hand off to the app via its custom URL scheme, carrying the code
    (or error) along so the app can complete the exchange itself.
    """
    raise AppError("Use the secure /api/v1/auth/linkedin/callback-v2 endpoint", 410)


@router.post("/linkedin/exchange")
async def linkedin_exchange(
    payload: LinkedInExchangeRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict:
    raise AppError("Use the secure one-time LinkedIn verification flow", 410)


@router.post("/apple/exchange")
async def apple_exchange(
    payload: AppleExchangeRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict:
    claims = await apple_oauth.verify_identity_token(payload.identity_token)
    user, tokens, is_new_user = await auth_service.apple_auth(
        claims, payload.full_name
    )
    return {
        "user": user.model_dump(by_alias=True),
        "isNewUser": is_new_user,
        **tokens.model_dump(by_alias=True),
    }


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict:
    await auth_service.request_password_reset(payload.email, str(request.base_url))
    # Always the same response, regardless of whether the email exists.
    return {"message": "If that email exists, a reset link has been sent."}


_RESET_PAGE_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Reset your password</title>
  <style>
    body {{ font-family: -apple-system, sans-serif; background: #0B1020; color: #fff;
           display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; }}
    .card {{ background: #151B33; padding: 32px; border-radius: 16px; width: 100%; max-width: 360px; }}
    h2 {{ margin-top: 0; }}
    input {{ width: 100%; padding: 12px; margin: 8px 0 16px; border-radius: 8px; border: 1px solid #2E3858;
             background: #0B1020; color: #fff; box-sizing: border-box; font-size: 15px; }}
    button {{ width: 100%; padding: 12px; border-radius: 8px; border: none; background: #7c5cff;
              color: #fff; font-weight: bold; font-size: 15px; cursor: pointer; }}
    .msg {{ color: {msg_color}; margin-bottom: 16px; }}
  </style>
</head>
<body>
  <div class="card">
    <h2>Reset your password</h2>
    {body}
  </div>
</body>
</html>
"""


@router.get("/reset-password", response_class=HTMLResponse)
async def reset_password_page(token: str = "") -> HTMLResponse:
    if not token:
        body = '<p class="msg">This reset link is missing a token.</p>'
        return HTMLResponse(_RESET_PAGE_TEMPLATE.format(body=body, msg_color="#ff6b6b"))
    body = f"""
      <form method="post" action="/api/v1/auth/reset-password">
        <input type="hidden" name="token" value="{escape(token)}">
        <input type="password" id="p1" name="new_password" placeholder="New password (8 or more characters)" minlength="8" autocomplete="new-password" required>
        <input type="password" id="p2" name="confirm_password" placeholder="Type it again" minlength="8" autocomplete="new-password" required>
        <label><input type="checkbox" style="width:auto" onclick="p1.type=p2.type=this.checked?'text':'password'"> Show password</label>
        <button type="submit">Set new password</button>
      </form>
    """
    return HTMLResponse(_RESET_PAGE_TEMPLATE.format(body=body, msg_color="#fff"))


@router.post("/reset-password", response_class=HTMLResponse)
async def reset_password_submit(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    token: Annotated[str, Form()],
    new_password: Annotated[str, Form()],
    confirm_password: Annotated[str | None, Form()] = None,
) -> HTMLResponse:
    try:
        if confirm_password is not None and confirm_password != new_password:
            raise AppError("The two passwords don't match. Go back and try again.", 422)
        await auth_service.reset_password(token, new_password)
    except AppError as e:
        body = f'<p class="msg">{e.message}</p>'
        return HTMLResponse(_RESET_PAGE_TEMPLATE.format(body=body, msg_color="#ff6b6b"))
    body = '<p class="msg">Your password has been reset. You can now sign in from the app.</p>'
    return HTMLResponse(_RESET_PAGE_TEMPLATE.format(body=body, msg_color="#6bffb3"))
