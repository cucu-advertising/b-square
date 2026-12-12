# Founding members kit

Goal: get 15–20 **real** founders and business owners onto B Square with
complete profiles before (or right after) the Play Store launch, so the first
people who join find a network worth staying in.

Don't put fictional people in the production app. For screenshots, QA and
reviewer walkthroughs, use `backend-mobile/scripts/seed_demo_profiles.py`
against a local or staging database (it refuses anything else).

## 1. Who to invite (aim for 25 to land 15–20)

- The team, and the people B Square already knows: clients, partners,
  advisers, investors.
- A spread of industries and cities, so Discover doesn't show ten of the same
  thing.
- People who'll actually reply to a connection request in the first week.

## 2. Invite message (WhatsApp / email / DM)

> Hi {name}, we're opening B Square, a private network for founders and
> business owners, and I'd love you to be one of the founding members.
> It takes about 3 minutes: download the app, tap **Continue with LinkedIn**,
> and fill in your profile. I'll approve you myself.
> Android: {Play link} · iPhone: {App Store link}

## 3. "Make your profile count" checklist (send after they're approved)

- [ ] A clear photo of your face (not a logo)
- [ ] Headline: role + company, e.g. "Founder at Acme Foods"
- [ ] Bio of 2–3 lines: what you do, who you want to meet
- [ ] City set and location on, so you show up in **Nearby**
- [ ] "Looking for" and interests filled in, since Discover uses them
- [ ] Send 3 connection requests in your first week

## 4. Admin side

- Approve founding members quickly (Admin → Admission), the same day if possible.
- Personally connect with each new member and send a short hello message.
- Track: invited → applied → approved → profile complete → first connection.

## 5. Play Console "App access"

Reviewers need a working sign-in. Create **one** clearly named reviewer
account through the normal sign-up (e.g. `playreview@…` on your own domain),
approve it in Admin, and put its credentials only in Play Console → App
content → App access. Don't commit them to the repo.
