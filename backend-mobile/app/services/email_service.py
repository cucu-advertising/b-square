from html import escape
from typing import Any

import httpx

from app.core.config import get_settings

_RESEND_URL = "https://api.resend.com/emails"


async def send_password_reset_email(*, to_email: str, reset_url: str) -> None:
    settings = get_settings()
    if not settings.resend_api_key:
        # No API key configured — skip silently in dev rather than crash the
        # request. In production this should always be set.
        return

    html = f"""
    <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto;">
      <h2 style="color: #1a1a2e;">Reset your B Square password</h2>
      <p>We received a request to reset your password. Click the button below
      to choose a new one. This link expires in 1 hour.</p>
      <p style="margin: 24px 0;">
        <a href="{reset_url}"
           style="background: #7c5cff; color: white; padding: 12px 24px;
                  border-radius: 8px; text-decoration: none; font-weight: bold;">
          Reset Password
        </a>
      </p>
      <p style="color: #666; font-size: 13px;">
        If you didn't request this, you can safely ignore this email.
      </p>
    </div>
    """

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(
                _RESEND_URL,
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.resend_from_email,
                    "to": [to_email],
                    "subject": "Reset your B Square password",
                    "html": html,
                },
            )
            response.raise_for_status()
        except httpx.HTTPError:
            # A flaky email provider shouldn't surface as a 500 to the user,
            # and the request-reset endpoint always returns success
            # regardless, to avoid leaking whether an email exists.
            pass


async def send_login_code_email(*, to_email: str, code: str) -> bool:
    """Deliver a short-lived login code. Never log the code or recipient."""
    settings = get_settings()
    if not settings.resend_api_key:
        return False

    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#102758">
      <h2>Your B Square sign-in code</h2>
      <p>Enter this code in the B Square app to sign in:</p>
      <p style="font-size:32px;font-weight:700;letter-spacing:8px;padding:20px;background:#F1F5FC;text-align:center">{code}</p>
      <p>This code expires in 5 minutes. Never share it with anyone.</p>
      <p>If you didn't request this code, you can ignore this email.</p>
    </div>
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                _RESEND_URL,
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.resend_from_email,
                    "to": [to_email],
                    "subject": "Your B Square sign-in code",
                    "html": html,
                },
            )
            response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


async def send_signup_code_email(*, to_email: str, code: str) -> bool:
    """Email a new applicant's six-digit verification code via Resend."""
    settings = get_settings()
    if not settings.resend_api_key:
        return False
    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#102758">
      <h2>Verify your B Square email</h2>
      <p>Enter this code in the B Square app to continue your membership application.</p>
      <p style="font-size:32px;font-weight:700;letter-spacing:8px;padding:20px;background:#F1F5FC;text-align:center">{code}</p>
      <p>This code expires in 5 minutes. Never share it with anyone.</p>
      <p>If you didn't request this email, you can ignore it.</p>
    </div>
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                _RESEND_URL,
                headers={
                    "Authorization": f"Bearer {settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": settings.resend_from_email,
                    "to": [to_email],
                    "subject": "Verify your B Square email",
                    "html": html,
                },
            )
            response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


async def _send(*, to: list[str], subject: str, body: str) -> bool:
    settings = get_settings()
    if not settings.resend_api_key or not to:
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                _RESEND_URL,
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json={
                    "from": settings.resend_from_email, "to": to, "subject": subject,
                    "html": f'<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#102758">{body}</div>',
                },
            )
            response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


async def send_entry_code_email(*, to_email: str, code: str) -> bool:
    return await _send(to=[to_email], subject=f"{code} is your B Square code", body=f"""
      <h2>Your B Square code</h2>
      <p style="font-size:32px;font-weight:700;letter-spacing:8px;padding:20px;background:#F1F5FC;text-align:center">{code}</p>
      <p>Enter it in the app to continue. It expires in 10 minutes. Never share it with anyone.</p>
      <p>If you didn't request this, you can ignore this email.</p>""")


async def send_approved_email(*, to_email: str, first_name: str) -> bool:
    return await _send(to=[to_email], subject="You're in. Welcome to B Square", body=f"""
      <h2>Welcome, {escape(first_name or "founder")}.</h2>
      <p>Your B Square membership is approved. Open the app and sign in the same way you
      applied: with this email address or with LinkedIn.</p>
      <p>Tip: members with a photo and a company logo are easier to recognise and trust.</p>""")


async def notify_reviewers(applicant: dict[str, Any]) -> bool:
    """Tell admins someone is waiting; slow review loses new members."""
    admins = [e.strip() for e in get_settings().bsquare_admin_emails.split(",") if e.strip()]
    details = " · ".join(escape(str(applicant.get(key) or "")) for key in ("roleTitle", "companyName", "city"))
    return await _send(to=admins, subject="New B Square application", body=f"""
      <h2>{escape(applicant.get("founderName") or "Someone")} is waiting for review</h2>
      <p>{details}</p>
      <p>In the app: Profile &rarr; Review founder applications.</p>""")
