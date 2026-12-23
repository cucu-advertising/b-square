from fastapi import APIRouter

from app.api.v1 import admission_review, application_images, auth, connections, email_code, email_entry, events, firebase_phone, signup_email, linkedin_admission, health, messages, notifications, users, ws

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admission_review.router)
api_router.include_router(linkedin_admission.router)
api_router.include_router(email_code.router)
api_router.include_router(signup_email.router)
api_router.include_router(email_entry.router)
api_router.include_router(application_images.router)
api_router.include_router(events.router)
api_router.include_router(firebase_phone.router)
api_router.include_router(users.router)
api_router.include_router(connections.router)
api_router.include_router(notifications.router)
api_router.include_router(messages.router)
api_router.include_router(ws.router)
