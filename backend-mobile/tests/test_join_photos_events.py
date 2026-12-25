"""Joining, photos, nearby and events against the isolated CI MongoDB service."""
import asyncio
from datetime import timedelta
import os

import httpx
from httpx import ASGITransport, AsyncClient
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("BSQUARE_TEST_INTEGRATION") != "1",
    reason="Integration test requires isolated MongoDB and explicit opt-in",
)
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run an async scenario with a fresh database, captured mail and temp uploads."""
    assert "/bsquare_ci_" in os.environ.get("MONGODB_URI", ""), "Refusing to run against non-CI MongoDB"
    from app.api.v1 import admission_review, auth, email_entry, linkedin_admission
    from app.core.config import get_settings
    from app.db.connection import close_db, connect_db, get_db
    from app.main import app

    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    mail = {"codes": [], "approved": [], "reviewers": []}

    async def code_mail(*, to_email, code):
        mail["codes"].append((to_email, code))
        return True

    async def approved_mail(*, to_email, first_name):
        mail["approved"].append(to_email)

    async def reviewer_mail(applicant):
        mail["reviewers"].append(applicant["email"])

    monkeypatch.setattr(email_entry, "send_entry_code_email", code_mail)
    monkeypatch.setattr(admission_review, "send_approved_email", approved_mail)
    monkeypatch.setattr(auth, "notify_reviewers", reviewer_mail)
    monkeypatch.setattr(linkedin_admission, "notify_reviewers", reviewer_mail)

    def runner(scenario):
        async def go():
            await connect_db()
            db = get_db()
            assert db.name.startswith("bsquare_ci_")
            try:
                for name in await db.list_collection_names():
                    await db[name].delete_many({})
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t/api/v1") as client:
                    await scenario(client, db, mail)
            finally:
                await close_db()
        asyncio.run(go())
    return runner


async def member(db, email, **fields):
    from app.core.security import create_access_token
    from app.models.user import new_user_document
    doc = new_user_document(email=email, **{
        "firstName": "Test", "membershipStatus": "approved", "verificationStatus": "approved", **fields})
    doc.pop("oauthLinkedinSub"), doc.pop("oauthAppleSub"), doc.pop("dinNumber")
    await db.users.insert_one(doc)
    return str(doc["_id"]), {"Authorization": f"Bearer {create_access_token(str(doc['_id']))}"}


async def admin(db):
    return await member(db, os.environ["BSQUARE_ADMIN_EMAILS"].split(",")[0])


def test_one_email_door_from_first_code_to_approved_member(run, tmp_path):
    async def scenario(client, db, mail):
        email = "founder@gmail.com"
        assert (await client.post("/auth/email/start", json={"email": email})).status_code == 200
        r = await client.post("/auth/email/start", json={"email": email})
        assert r.status_code == 429, "An instant resend must say so, not pretend"
        code = mail["codes"][-1][1]
        wrong = "000000" if code != "000000" else "111111"
        assert (await client.post("/auth/email/verify", json={"email": email, "code": wrong})).status_code == 401
        r = await client.post("/auth/email/verify", json={"email": email, "code": code})
        assert r.json()["status"] == "new", r.text
        assert (await client.post("/auth/email/verify", json={"email": email, "code": code})).status_code == 401

        r = await client.post("/auth/register-verified", json={  # No password.
            "name": "Asha Patil", "email": email, "businessName": "Patil Foods", "city": "pune, Maharashtra",
            "roleTitle": "Founder", "verificationType": "work_email", "verificationToken": r.json()["verificationToken"]})
        assert r.status_code == 200, r.text
        assert "accessToken" not in r.json()
        token = r.json()["imageUploadToken"]
        stored = await db.users.find_one({"email": email})
        assert (stored["city"], stored["verificationType"], stored["passwordHash"]) == ("Pune", "personal_email", "")
        assert mail["reviewers"] == [email]

        files = {"profilePhoto": ("me.png", PNG, "image/png"), "companyLogo": ("logo.png", PNG, "image/png")}
        r = await client.post("/auth/application/images", data={"uploadToken": "x" * 40}, files=files)
        assert r.status_code == 401
        r = await client.post("/auth/application/images", data={"uploadToken": token}, files=files)
        assert r.status_code == 200, r.text
        assert (tmp_path / r.json()["companyLogo"].removeprefix("/uploads/")).exists()
        r = await client.post("/auth/application/images", data={"uploadToken": token},
                              files={"profilePhoto": ("x.txt", b"not an image", "text/plain")})
        assert r.status_code == 400

        async def sign_in():
            await db.email_entry_codes.delete_many({})
            await client.post("/auth/email/start", json={"email": email})
            return await client.post("/auth/email/verify", json={"email": email, "code": mail["codes"][-1][1]})

        r = await sign_in()
        assert r.json() == {"status": "pending"}, "Applicants see their status and get no session"

        _, headers = await admin(db)
        r = await client.post(f"/admin/admission/{stored['_id']}/approve", headers=headers,
                              json={"evidenceNote": "Checked company registration"})
        assert r.status_code == 200 and mail["approved"] == [email]
        r = await client.post("/auth/application/images", data={"uploadToken": token}, files=files)
        assert r.status_code == 401, "Token stops working once the application is decided"
        r = await sign_in()
        assert r.json()["status"] == "signed_in" and r.json()["accessToken"]

        await db.users.update_one({"email": email}, {"$set": {"membershipStatus": "rejected"}})
        r = await sign_in()
        assert r.status_code == 403 and "accessToken" not in r.json()
    run(scenario)


def test_email_failures_and_blocked_addresses_are_honest(run, monkeypatch):
    from app.api.v1 import email_entry
    from app.core.config import get_settings

    async def scenario(client, db, mail):
        async def verify(email):
            await client.post("/auth/email/start", json={"email": email})
            return await client.post("/auth/email/verify", json={"email": email, "code": mail["codes"][-1][1]})
        assert (await verify("a@mailinator.com")).status_code == 422
        monkeypatch.setattr(get_settings(), "allow_personal_email_applications", False)
        assert (await verify("b@gmail.com")).status_code == 422

        async def broken(**_):
            return False
        monkeypatch.setattr(email_entry, "send_entry_code_email", broken)
        assert (await client.post("/auth/email/start", json={"email": "c@acme.in"})).status_code == 503
        assert await db.email_entry_codes.find_one({"_id": "c@acme.in"}) is None, "Retry must be possible at once"
    run(scenario)


def test_nearby_filters_by_city_and_shows_logo(run):
    async def scenario(client, db, mail):
        _, me = await member(db, "me@acme.in", city="Pune")
        await member(db, "a@acme.in", city="pune", companyLogo="/uploads/logos/a.png")
        await member(db, "b@acme.in", city="Pune, Maharashtra")
        await member(db, "c@acme.in", city="Mumbai")
        await member(db, "d@acme.in", city="Pune", membershipStatus="pending")
        r = await client.get("/users/discover", params={"city": "Pune"}, headers=me)
        assert len(r.json()) == 2
        assert "/uploads/logos/a.png" in [u["companyLogo"] for u in r.json()]
        assert len((await client.get("/users/discover", headers=me)).json()) == 3
        r = await client.patch("/users/me/profile", json={"city": "bengaluru"}, headers=me)
        assert r.json()["city"] == "Bangalore"
    run(scenario)


def test_image_cleanup_never_removes_another_members_photo(run, tmp_path):
    async def scenario(client, db, mail):
        _, victim = await member(db, "v@acme.in")
        r = await client.post("/users/me/images", headers=victim, files={"profilePhoto": ("p.png", PNG, "image/png")})
        path = r.json()["profilePhoto"]
        disk = tmp_path / path.removeprefix("/uploads/")
        _, attacker = await member(db, "x@acme.in", profilePhoto=path)
        assert (await client.request("DELETE", "/auth/me", json={}, headers=attacker)).status_code == 200
        assert disk.exists()
        await client.post("/users/me/images", headers=victim, files={"profilePhoto": ("p.png", PNG, "image/png")})
        assert not disk.exists(), "A replaced photo is cleaned up"
        assert (await client.request("DELETE", "/auth/me", json={}, headers=victim)).status_code == 200
        assert not list((tmp_path / "profiles").iterdir()), "Deleting an account deletes its photos"
    run(scenario)


def test_events_import_limits_and_moderation(run, monkeypatch):
    from app.core.config import get_settings
    from app.services import events_feed

    soon = events_feed.today_in_india() + timedelta(days=5)
    calls = []

    async def search(client, query):
        calls.append(query)
        return [{"title": "Founders Summit", "date": {"start_date": f"{soon:%b} {soon.day}"},
                 "address": ["Baner", "Pune, India"], "link": "https://example.com/e"}]

    async def scenario(client, db, mail):
        _, me = await member(db, "me@acme.in", city="pune")
        _, boss = await admin(db)
        r = await client.get("/events", headers=me)
        assert r.json() == {"city": "Pune", "events": []} and not calls, "No key: no search, no invented events"

        monkeypatch.setattr(get_settings(), "serpapi_api_key", "k")
        monkeypatch.setattr(events_feed, "_search", search)
        pages = await asyncio.gather(*(client.get("/events", headers=me) for _ in range(5)))
        assert all(p.status_code == 200 for p in pages)
        assert len(calls) == 2, "Parallel opens share one refresh"
        events = (await client.get("/events", headers=me)).json()["events"]
        assert [e["title"] for e in events] == ["Founders Summit"], "Duplicates are merged"

        await client.get("/events", params={"city": "Nowhereville"}, headers=me)
        assert len(calls) == 2, "Arbitrary cities cannot spend search credit"
        assert (await client.get("/events", params={"city": "Mumbai"}, headers=me)).json()["events"] == []
        assert len(calls) == 4

        assert (await client.delete(f"/events/{events[0]['id']}", headers=me)).status_code == 403
        assert (await client.delete(f"/events/{events[0]['id']}", headers=boss)).status_code == 200
        await db.event_feeds.delete_many({})
        assert (await client.get("/events", headers=me)).json()["events"] == [], "Removed events stay removed"

        new = {"title": "MSME Meet", "city": "Pune", "startDate": soon.isoformat(), "url": "https://example.com/m"}
        assert (await client.post("/events", json=new, headers=me)).status_code == 403
        assert (await client.post("/events", json={**new, "url": "http://x"}, headers=boss)).status_code == 422
        assert (await client.post("/events", json=new, headers=boss)).status_code == 201
        assert (await client.post("/events", json=new, headers=boss)).status_code == 409

        monkeypatch.setattr(get_settings(), "events_daily_search_limit", 0)
        await db.event_feeds.delete_many({})
        before = len(calls)
        await client.get("/events", headers=me)
        assert len(calls) == before, "Daily limit stops searches"

        async def down(*_):
            raise httpx.ConnectError("https://serpapi.com?api_key=k")
        monkeypatch.setattr(events_feed, "_search", down)
        monkeypatch.setattr(get_settings(), "events_daily_search_limit", 99)
        await db.event_feeds.delete_many({})
        r = await client.get("/events", headers=me)
        assert [e["title"] for e in r.json()["events"]] == ["MSME Meet"], "Provider outage keeps stored events"
    run(scenario)


def test_connection_request_pushes_to_the_recipients_phone(run, monkeypatch):
    from app.services import push_service

    sent, tickets = [], []

    class FakeExpo:
        def __init__(self, **_): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass

        async def post(self, url, headers, json):
            sent.extend(json)
            return httpx.Response(200, json={"data": tickets or [{"status": "ok"}] * len(json)},
                                  request=httpx.Request("POST", url))

    monkeypatch.setattr(push_service.httpx, "AsyncClient", FakeExpo)
    phone = {"token": "ExponentPushToken[phone-1]"}

    async def scenario(client, db, mail):
        a, asha = await member(db, "a@acme.in", founderName="Asha Patil")
        b, ravi = await member(db, "b@acme.in")
        c, meera = await member(db, "c@acme.in")
        assert (await client.put("/notifications/push-token", json=phone)).status_code == 401
        assert (await client.put("/notifications/push-token", json={"token": "x"}, headers=ravi)).status_code == 422
        assert (await client.put("/notifications/push-token", json=phone, headers=ravi)).status_code == 200

        r = await client.post(f"/connections/request/{b}", headers=asha)
        assert r.status_code == 200 and "notice" not in r.json()
        assert [(m["to"], m["body"]) for m in sent] == [(phone["token"], "Asha Patil wants to connect")]

        await client.delete(f"/connections/request/{r.json()['requestId']}", headers=asha)
        assert (await client.post(f"/connections/request/{b}", headers=asha)).status_code == 200
        assert len(sent) == 1, "Cancel and re-send must not buzz again"

        await client.post(f"/users/{c}/block", headers=ravi)
        assert (await client.post(f"/connections/request/{b}", headers=meera)).status_code == 404
        assert len(sent) == 1, "Blocked members cannot reach the phone"

        await client.request("DELETE", "/notifications/push-token", json=phone, headers=asha)
        assert await db.push_tokens.count_documents({}) == 1, "Only the owner can turn a phone off"
        await client.put("/notifications/push-token", json=phone, headers=meera)
        assert (await db.push_tokens.find_one({}))["userId"] == c, "A shared phone follows the current sign-in"

        tickets.append({"status": "error", "details": {"error": "DeviceNotRegistered"}})
        assert (await client.post(f"/connections/request/{c}", headers=asha)).status_code == 200
        assert await db.push_tokens.count_documents({}) == 0, "Uninstalled phones are forgotten"
    run(scenario)


def test_live_app_codes_never_fail_silently(run, monkeypatch):
    """The version already in the stores uses these two endpoints."""
    from app.api.v1 import email_code, signup_email

    sent, delivered = [], [True]

    def fake(kind):
        async def send(*, to_email, code=None):
            sent.append((kind, to_email))
            return delivered[0]
        return send

    monkeypatch.setattr(signup_email, "send_signup_code_email", fake("join code"))
    monkeypatch.setattr(signup_email, "send_already_applied_email", fake("already joined"))
    monkeypatch.setattr(email_code, "send_login_code_email", fake("login code"))
    monkeypatch.setattr(email_code, "send_no_account_email", fake("no account"))

    async def scenario(client, db, mail):
        await member(db, "member@acme.in")
        join, login = "/auth/signup-email/request", "/auth/email-code/request"
        answers = [await client.post(path, json={"email": email})
                   for path in (join, login) for email in ("new@acme.in", "member@acme.in")]
        assert [kind for kind, _ in sent] == ["join code", "already joined", "no account", "login code"]
        assert {r.status_code for r in answers} == {200}
        assert answers[0].json() == answers[1].json() and answers[2].json() == answers[3].json(), "Never reveal members"

        delivered[0] = False
        for path in (join, login):
            for email in ("other@acme.in", "member@acme.in"):
                await db.email_login_codes.delete_many({})
                assert (await client.post(path, json={"email": email})).status_code == 503
        for _ in range(5):
            r = await client.post(join, json={"email": "other@acme.in"})
        assert r.status_code == 429
    run(scenario)


def test_password_reset_needs_matching_passwords_and_new_industries_save(run):
    async def scenario(client, db, mail):
        user_id, headers = await member(db, "a@acme.in", resetPasswordToken="tok",
                                        resetPasswordExpires=__import__("datetime").datetime.utcnow() + timedelta(hours=1))
        page = (await client.get("/auth/reset-password", params={"token": '"><script>x</script>'})).text
        assert "confirm_password" in page and "<script>x" not in page
        form = {"token": "tok", "new_password": "good-password-1", "confirm_password": "good-password-2"}
        assert "match" in (await client.post("/auth/reset-password", data=form)).text
        form["confirm_password"] = form["new_password"]
        assert "has been reset" in (await client.post("/auth/reset-password", data=form)).text
        for industry in ("Hotels & Hospitality", "Teaching & Training", "Green & Sustainability"):
            r = await client.patch("/users/me/profile", json={"industry": industry}, headers=headers)
            assert r.json()["industry"] == industry
    run(scenario)


def test_expired_linkedin_sign_in_returns_to_the_app(run):
    async def scenario(client, db, mail):
        r = await client.get("/auth/linkedin/callback-v2", params={"state": "used", "code": "x"})
        assert r.status_code == 302 and r.headers["location"].startswith("bsquare://linkedin-callback?error=")
    run(scenario)


def test_app_and_server_offer_the_same_industries():
    from pathlib import Path
    import re

    from app.core.constants import INDUSTRIES
    source = (Path(__file__).parents[2] / "mobile/lib/industries.ts").read_text()
    assert re.findall(r"'([^']+)'", source.split("[", 1)[1]) == INDUSTRIES
