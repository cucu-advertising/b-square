from datetime import datetime, timedelta
import secrets
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.models.user import new_user_document
from app.core.cities import canonical_city
from app.services.admission import can_apply_with, is_eligible_role, is_work_email
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.services import email_service
from app.services.upload_service import delete_image
from app.schemas.auth import (
    LoginRequest,
    OnboardingRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)


def _user_id(user: dict[str, Any]) -> str:
    return str(user["_id"])


def serialize_user(user: dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=_user_id(user),
        firstName=user.get("firstName", ""),
        lastName=user.get("lastName", ""),
        email=user["email"],
        profilePhoto=user.get("profilePhoto"),
        companyLogo=user.get("companyLogo"),
        businessGallery=user.get("businessGallery", []),
        verificationType=user.get("verificationType", "din"),
        verificationStatus=user.get("verificationStatus", "unverified"),
        membershipStatus=user.get("membershipStatus", "approved"),
        dinNumber=user.get("dinNumber"),
        dinDirectorName=user.get("dinDirectorName"),
        linkedinUrl=user.get("linkedinUrl"),
        successionPrevDin=user.get("successionPrevDin"),
        successionNewDin=user.get("successionNewDin"),
        successionDocNote=user.get("successionDocNote"),
        businessName=user.get("businessName", ""),
        industry=user.get("industry", ""),
        city=user.get("city", ""),
        bio=user.get("bio", ""),
        founderName=user.get("founderName", ""),
        companyName=user.get("companyName", ""),
        role=user.get("role", ""),
        headline=user.get("headline", ""),
        yearFounded=user.get("yearFounded", ""),
        companySize=user.get("companySize", ""),
        revenueRange=user.get("revenueRange", ""),
        businessGoal=user.get("businessGoal", ""),
        lookingFor=user.get("lookingFor", []),
        businessInterests=user.get("businessInterests", []),
        latitude=user.get("latitude"),
        longitude=user.get("longitude"),
        locationEnabled=user.get("locationEnabled", False),
        onboardingComplete=user.get("onboardingComplete", False),
    )


class AuthService:
    def __init__(self, users: UserRepository, refresh_tokens: RefreshTokenRepository):
        self.users = users
        self.refresh_tokens = refresh_tokens

    async def _issue_tokens(self, user: dict[str, Any]) -> TokenResponse:
        if "pending" in (user.get("membershipStatus"), user.get("verificationStatus")):
            raise AppError("Your application is still being reviewed. We'll email you as soon as you're approved.", 403)
        if user.get("membershipStatus") in ("pending", "rejected", "suspended") or user.get("verificationStatus") in ("pending", "rejected", "suspended"):
            raise AppError("Membership must be approved before sign-in", 403)
        if user.get("isActive") is False or user.get("isBlocked") is True:
            raise AppError("Account unavailable", 403)
        user_id = _user_id(user)
        access_token = create_access_token(user_id)
        refresh_token, expires_at = create_refresh_token(user_id)
        await self.refresh_tokens.save(user_id, refresh_token, expires_at.replace(tzinfo=None))
        return TokenResponse(accessToken=access_token, refreshToken=refresh_token)

    async def register(self, payload: RegisterRequest, *, issue_tokens: bool = False) -> tuple[UserResponse, TokenResponse | None]:
        # Registration is an application, never an active membership.
        if not is_eligible_role(payload.role_title):
            raise AppError("Founder or business-owner role required", 422)
        if payload.verification_type == "work_email" and not can_apply_with(str(payload.email)):
            raise AppError("A verified company email is required", 422)
        email = payload.email.lower()
        # Recorded from the address itself so reviewers see what was really verified.
        verification_type = payload.verification_type
        if verification_type == "work_email" and not is_work_email(email):
            verification_type = "personal_email"
        existing = await self.users.find_by_email(email)
        if existing:
            raise AppError("An account with this email already exists", 409)

        if payload.verification_type == "din" and payload.din_number:
            din_existing = await self.users.find_by_din(payload.din_number.strip())
            if din_existing:
                raise AppError("This DIN is already registered", 409)

        first_name = payload.resolved_first_name()
        last_name = payload.resolved_last_name()
        if not first_name:
            raise AppError("First name is required", 400)

        document = new_user_document(
            firstName=first_name,
            lastName=last_name,
            email=email,
            passwordHash=hash_password(payload.password) if payload.password else "",
            businessName=payload.business_name.strip(),
            industry=payload.industry,
            city=canonical_city(payload.city),
            bio=payload.bio.strip(),
            verificationType=verification_type,
            dinNumber=payload.din_number.strip() if payload.verification_type == "din" else None,
            dinDirectorName=payload.din_director_name.strip()
            if payload.verification_type == "din"
            else None,
            linkedinUrl=payload.linkedin_url.strip() if payload.verification_type == "linkedin" else None,
            successionPrevDin=payload.succession_prev_din.strip() if payload.succession_prev_din else None,
            successionNewDin=payload.succession_new_din.strip() if payload.succession_new_din else None,
            successionDocNote=payload.succession_doc_note.strip()
            if payload.verification_type == "succession"
            else None,
            latitude=payload.resolved_latitude(),
            longitude=payload.resolved_longitude(),
            locationEnabled=payload.location_enabled,
            founderName=f"{first_name} {last_name}".strip(),
            companyName=payload.business_name.strip(),
            role=payload.role_title.strip(),
            roleTitle=payload.role_title.strip(),
            membershipStatus="pending",
            verificationStatus="pending",
            emailVerifiedAt=datetime.utcnow(),
        )

        try:
            user = await self.users.create(document)
        except DuplicateKeyError as exc:
            key_pattern = (exc.details or {}).get("keyPattern") or {}
            if "dinNumber" in key_pattern:
                raise AppError("This DIN is already registered", 409) from exc
            raise AppError("An account with this email already exists", 409) from exc

        # Do not issue networking JWTs to new applicants.
        return serialize_user(user), None

    async def linkedin_auth(
        self, claims: dict[str, Any]
    ) -> tuple[UserResponse, TokenResponse, bool]:
        """Signs in (or signs up) a user via a verified LinkedIn ID token's claims.

        Returns (user, tokens, is_new_user) so the caller can route a brand
        new account into the onboarding flow.
        """
        sub = claims.get("sub")
        if not sub:
            raise AppError("LinkedIn sign-in failed: missing subject", 401)
        email = (claims.get("email") or "").lower().strip()

        user = await self.users.find_by_linkedin_sub(sub)
        if user:
            tokens = await self._issue_tokens(user)
            return serialize_user(user), tokens, False

        if email:
            existing = await self.users.find_by_email(email)
            if existing:
                # Link this LinkedIn identity to the existing email/password account.
                updated = await self.users.update(
                    str(existing["_id"]), {"oauthLinkedinSub": sub}
                )
                tokens = await self._issue_tokens(updated or existing)
                return serialize_user(updated or existing), tokens, False

        given_name = (claims.get("given_name") or "").strip()
        family_name = (claims.get("family_name") or "").strip()
        if not given_name:
            full_name = (claims.get("name") or "").strip()
            parts = full_name.split(None, 1)
            given_name = parts[0] if parts else "Member"
            family_name = parts[1] if len(parts) > 1 else ""

        document = new_user_document(
            firstName=given_name or "Member",
            lastName=family_name,
            email=email,
            oauthLinkedinSub=sub,
            profilePhoto=claims.get("picture"),
            founderName=f"{given_name} {family_name}".strip(),
        )
        try:
            user = await self.users.create(document)
        except DuplicateKeyError as exc:
            raise AppError("An account with this email already exists", 409) from exc

        tokens = await self._issue_tokens(user)
        return serialize_user(user), tokens, True

    async def apple_auth(
        self, claims: dict[str, Any], full_name: str | None = None
    ) -> tuple[UserResponse, TokenResponse, bool]:
        """Signs in (or signs up) a user via a verified Apple identity token.

        Apple only includes the user's name in its native-SDK response on the
        FIRST authorization ever, and never puts it in the token itself — the
        client must capture and pass it along as `full_name` on that first
        call. Every call after that, name will be None; that's expected.
        """
        sub = claims.get("sub")
        if not sub:
            raise AppError("Apple sign-in failed: missing subject", 401)
        email = (claims.get("email") or "").lower().strip()

        user = await self.users.find_by_apple_sub(sub)
        if user:
            tokens = await self._issue_tokens(user)
            return serialize_user(user), tokens, False

        # Apple sign-in is not an enrollment shortcut for a founder-only network.
        # Existing linked, approved users may sign in above. New applicants
        # must use LinkedIn or work-email verification + independent review.
        raise AppError("Apply with verified work email or LinkedIn first", 403)

    async def request_password_reset(self, email: str, base_url: str) -> None:
        """Always succeeds from the caller's perspective (no email enumeration)."""
        user = await self.users.find_by_email(email.lower().strip())
        if not user:
            return
        token = secrets.token_urlsafe(32)
        expires = datetime.utcnow() + timedelta(hours=1)
        await self.users.update(
            str(user["_id"]),
            {"resetPasswordToken": token, "resetPasswordExpires": expires},
        )
        reset_url = f"{base_url.rstrip('/')}/api/v1/auth/reset-password?token={token}"
        await email_service.send_password_reset_email(
            to_email=user["email"], reset_url=reset_url
        )

    async def reset_password(self, token: str, new_password: str) -> None:
        user = await self.users.find_by_reset_token(token)
        if not user:
            raise AppError("This reset link is invalid or has expired", 400)
        expires = user.get("resetPasswordExpires")
        if not expires or expires < datetime.utcnow():
            raise AppError("This reset link is invalid or has expired", 400)
        await self.users.update(
            str(user["_id"]),
            {
                "passwordHash": hash_password(new_password),
                "resetPasswordToken": None,
                "resetPasswordExpires": None,
            },
        )

    async def delete_account(self, user_id: str, password: str | None) -> None:
        user = await self.users.find_by_id(user_id)
        if not user:
            raise AppError("User not found", 404)

        stored_hash = user.get("passwordHash")
        if stored_hash:
            # Password-based accounts must confirm their password.
            if not password or not verify_password(password, stored_hash):
                raise AppError("Incorrect password", 401)
        # OAuth-only accounts (e.g. LinkedIn) have no password — the JWT
        # required to reach this endpoint is proof enough of ownership.

        db = self.users.collection.database
        await db.connections.delete_many(
            {"$or": [{"userAId": user_id}, {"userBId": user_id}]}
        )
        await db.connection_requests.delete_many(
            {"$or": [{"fromUserId": user_id}, {"toUserId": user_id}]}
        )
        await db.conversations.delete_many(
            {"$or": [{"userAId": user_id}, {"userBId": user_id}]}
        )
        await db.messages.delete_many(
            {"$or": [{"senderId": user_id}, {"receiverId": user_id}]}
        )
        await db.notifications.delete_many(
            {"$or": [{"userId": user_id}, {"fromUserId": user_id}]}
        )
        await db.discover_passes.delete_many(
            {"$or": [{"fromUserId": user_id}, {"targetUserId": user_id}]}
        )
        await db.profile_views.delete_many(
            {"$or": [{"profileUserId": user_id}, {"viewerUserId": user_id}]}
        )
        await db.refresh_tokens.delete_many({"user_id": user_id})
        await db.push_tokens.delete_many({"userId": user_id})
        # Remove this user from anyone else's block list too.
        await db.users.update_many({}, {"$pull": {"blockedUserIds": user_id}})
        await self.users.collection.delete_one({"_id": user["_id"]})
        for path in (user.get("profilePhoto"), user.get("companyLogo"), *(user.get("businessGallery") or [])):
            await self._discard_image(path)

    async def _discard_image(self, path: str | None) -> None:
        """Delete an upload nobody uses any more.

        Onboarding accepts image paths from the client, so a path on this
        profile may belong to another member. Never delete one still in use.
        """
        if path and not await self.users.collection.find_one(
            {"$or": [{"profilePhoto": path}, {"companyLogo": path}, {"businessGallery": path}]}, {"_id": 1}
        ):
            delete_image(path)

    async def login(self, payload: LoginRequest) -> tuple[UserResponse, TokenResponse]:
        user = await self.users.find_by_email(payload.email.lower())
        if not user:
            raise AppError("This email doesn't exist", 401)
        password_hash = user.get("passwordHash")
        if not isinstance(password_hash, str) or not password_hash:
            raise AppError("This account uses a different sign-in method", 401)
        try:
            password_valid = verify_password(payload.password, password_hash)
        except (ValueError, TypeError):
            raise AppError("Password sign-in is unavailable for this account", 401)
        if not password_valid:
            raise AppError("The password is incorrect", 401)

        tokens = await self._issue_tokens(user)
        return serialize_user(user), tokens

    async def refresh(self, refresh_token: str) -> TokenResponse:
        stored = await self.refresh_tokens.find_valid(refresh_token)
        if not stored:
            raise AppError("Invalid or expired refresh token", 401)

        user = await self.users.find_by_id(stored["user_id"])
        if not user:
            raise AppError("User not found", 404)

        await self.refresh_tokens.delete(refresh_token)
        return await self._issue_tokens(user)

    async def logout(self, refresh_token: str) -> None:
        await self.refresh_tokens.delete(refresh_token)

    async def get_me(self, user_id: str) -> UserResponse:
        user = await self.users.find_by_id(user_id)
        if not user:
            raise AppError("User not found", 404)
        return serialize_user(user)

    async def get_public_profile(self, user_id: str) -> UserResponse:
        user = await self.users.find_by_id(user_id)
        if not user:
            raise AppError("User not found", 404)
        return serialize_user(user)

    async def discover_users(self, user_id: str) -> list[UserResponse]:
        users = await self.users.list_discoverable(user_id)
        return [serialize_user(user) for user in users]

    async def complete_onboarding(self, user_id: str, payload: OnboardingRequest) -> UserResponse:
        user = await self.users.find_by_id(user_id)
        if not user:
            raise AppError("User not found", 404)

        updates: dict[str, Any] = {
            "founderName": payload.founder_name.strip(),
            "companyName": payload.company_name.strip(),
            "role": payload.role.strip(),
            "headline": payload.headline.strip(),
            "yearFounded": payload.year_founded,
            "companySize": payload.company_size,
            "revenueRange": payload.revenue_range,
            "businessGoal": payload.business_goal,
            "lookingFor": payload.looking_for,
            "businessInterests": payload.business_interests,
            "onboardingComplete": True,
        }

        if payload.profile_photo:
            updates["profilePhoto"] = payload.profile_photo
        if payload.company_logo:
            updates["companyLogo"] = payload.company_logo
        if payload.business_gallery:
            updates["businessGallery"] = payload.business_gallery
        if payload.latitude is not None:
            updates["latitude"] = payload.latitude
        if payload.longitude is not None:
            updates["longitude"] = payload.longitude
        if payload.location_enabled is not None:
            updates["locationEnabled"] = payload.location_enabled

        updated = await self.users.update(user_id, updates)
        return serialize_user(updated or user)

    async def update_profile(self, user_id: str, payload: ProfileUpdateRequest) -> UserResponse:
        user = await self.users.find_by_id(user_id)
        if not user:
            raise AppError("User not found", 404)

        founder = payload.founder_name.strip()
        first = payload.first_name.strip()
        last = payload.last_name.strip()
        if not founder and (first or last):
            founder = f"{first} {last}".strip()
        if founder and not first and not last:
            parts = founder.split(None, 1)
            first = parts[0] if parts else ""
            last = parts[1] if len(parts) > 1 else ""

        company = payload.company_name.strip() or payload.business_name.strip()
        business = payload.business_name.strip() or company

        updates: dict[str, Any] = {
            "firstName": first,
            "lastName": last,
            "founderName": founder,
            "city": payload.city,
            "industry": payload.industry,
            "bio": payload.bio.strip(),
            "headline": payload.headline.strip() or "I'm a Member of BSquare",
            "businessName": business,
            "companyName": company,
            "role": payload.role.strip(),
            "yearFounded": payload.year_founded,
            "companySize": payload.company_size,
            "revenueRange": payload.revenue_range,
            "businessGoal": payload.business_goal,
            "lookingFor": payload.looking_for,
            "businessInterests": payload.business_interests,
            "linkedinUrl": payload.linkedin_url.strip() or None,
        }

        # PATCH semantics: only change fields the caller explicitly supplied.
        # The Pydantic model has defaults for every field. Persisting those defaults
        # would silently blank city, company, interests and verification details.
        supplied = payload.model_fields_set
        field_map = {
            "firstName": {"first_name", "last_name", "founder_name"},
            "lastName": {"first_name", "last_name", "founder_name"},
            "founderName": {"first_name", "last_name", "founder_name"},
            "city": {"city"},
            "industry": {"industry"},
            "bio": {"bio"},
            "headline": {"headline"},
            "businessName": {"business_name", "company_name"},
            "companyName": {"business_name", "company_name"},
            "role": {"role"},
            "yearFounded": {"year_founded"},
            "companySize": {"company_size"},
            "revenueRange": {"revenue_range"},
            "businessGoal": {"business_goal"},
            "lookingFor": {"looking_for"},
            "businessInterests": {"business_interests"},
            "linkedinUrl": {"linkedin_url"},
        }
        updates = {key: value for key, value in updates.items() if supplied & field_map[key]}
        if not updates:
            return serialize_user(user)
        updated = await self.users.update(user_id, updates)
        return serialize_user(updated or user)

    async def update_images(
        self,
        user_id: str,
        *,
        profile_photo: str | None = None,
        company_logo: str | None = None,
        business_gallery: list[str] | None = None,
    ) -> UserResponse:
        user = await self.users.find_by_id(user_id)
        if not user:
            raise AppError("User not found", 404)

        updates: dict[str, Any] = {}
        if profile_photo is not None:
            updates["profilePhoto"] = profile_photo
        if company_logo is not None:
            updates["companyLogo"] = company_logo
        if business_gallery is not None:
            if len(business_gallery) > 4:
                raise AppError("Business gallery supports up to 4 photos")
            updates["businessGallery"] = business_gallery

        if not updates:
            return serialize_user(user)

        updated = await self.users.update(user_id, updates)
        for field in ("profilePhoto", "companyLogo"):
            if field in updates and user.get(field) != updates[field]:
                await self._discard_image(user.get(field))
        return serialize_user(updated or user)
