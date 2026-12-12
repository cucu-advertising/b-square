#!/usr/bin/env python3
"""Seed fictional demo members into a LOCAL or STAGING database only.

Use these profiles for development, QA, Play Store / App Store screenshots
and review walkthroughs. They are fictional and must never be shown to real
members as if they were real people, so this script refuses to touch any
database that does not look like a non-production one.

Every seeded document carries ``isDemoProfile: true`` and an email on the
reserved ``.invalid`` domain, so the whole set can be removed in one go.

Usage (from backend-mobile, inside the virtualenv):

    # Dry run: shows what would be written, changes nothing
    MONGODB_URI=mongodb://127.0.0.1:27017/bsquare_demo python scripts/seed_demo_profiles.py

    # Write the profiles
    MONGODB_URI=mongodb://127.0.0.1:27017/bsquare_demo python scripts/seed_demo_profiles.py --yes

    # Remove every demo profile again
    MONGODB_URI=mongodb://127.0.0.1:27017/bsquare_demo python scripts/seed_demo_profiles.py --remove --yes

Safety rules (all must pass before anything is written):
  * NODE_ENV must not be "production".
  * The database name in MONGODB_URI must contain one of:
    demo, dev, test, staging, local, qa.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NON_PROD_DB = re.compile(r"(demo|dev|test|staging|local|qa)", re.IGNORECASE)
DEMO_DOMAIN = "demo.bsquare.invalid"
DEMO_MARKER = {"isDemoProfile": True}

# Fictional people and companies. Any resemblance to real businesses is
# unintended; keep names generic and companies obviously made up.
PROFILES: list[dict] = [
    dict(first="Ananya", last="Rao", company="Lumen Grid Labs", role="Founder & CEO", industry="IT Services", city="Hyderabad", lat=17.4435, lng=78.3772,
         bio="Building scheduling software for mid-size clinics. Looking for hospital partners and a seed lead.", goal="investment",
         looking=["Investors", "Healthcare"], interests=["SaaS Partnerships", "Fundraising"], size="11-50", founded="2021"),
    dict(first="Vikram", last="Menon", company="Coastline Freight", role="Managing Director", industry="Logistics & Transport", city="Chennai", lat=13.0827, lng=80.2707,
         bio="Cold-chain trucking across South India. Expanding into pharma distribution.", goal="partnership",
         looking=["Manufacturers", "Pharmaceuticals"], interests=["B2B Sales", "Joint Ventures"], size="51-200", founded="2014"),
    dict(first="Farah", last="Siddiqui", company="Indigo Loom Studio", role="Founder", industry="Textiles & Garments", city="Jaipur", lat=26.9124, lng=75.7873,
         bio="Hand-block printed home textiles, exporting to boutiques in Europe.", goal="distribution",
         looking=["Exporters", "Retailers"], interests=["Import/Export"], size="11-50", founded="2018"),
    dict(first="Rahul", last="Bansal", company="Northstar Ledger", role="Co-founder", industry="Finance", city="Gurugram", lat=28.4595, lng=77.0266,
         bio="Automated bookkeeping for D2C brands. Happy to swap notes on GST tooling.", goal="clients",
         looking=["Startups", "Retailers"], interests=["SaaS Partnerships", "B2B Sales"], size="11-50", founded="2020"),
    dict(first="Meera", last="Kulkarni", company="Sahyadri Agro Foods", role="Director", industry="Food & Beverages", city="Pune", lat=18.5204, lng=73.8567,
         bio="Millet-based packaged snacks sold through modern trade in Maharashtra.", goal="distribution",
         looking=["Distributors", "Retailers"], interests=["Product Distribution"], size="51-200", founded="2016"),
    dict(first="Arjun", last="Pillai", company="Tidewater Marine Works", role="Founder", industry="Manufacturing", city="Kochi", lat=9.9312, lng=76.2673,
         bio="Fabrication for small ports and fishing harbours. Open to JV on government tenders.", goal="partnership",
         looking=["Government Bodies", "Manufacturers"], interests=["Joint Ventures", "Contract Manufacturing"], size="51-200", founded="2011"),
    dict(first="Sneha", last="Ghosh", company="Paperkite Learning", role="CEO", industry="Education", city="Kolkata", lat=22.5726, lng=88.3639,
         bio="After-school STEM programmes in 40 schools across Bengal.", goal="clients",
         looking=["Schools", "Investors"], interests=["Franchise Expansion"], size="11-50", founded="2019"),
    dict(first="Karan", last="Malhotra", company="Brickfield Realty", role="Partner", industry="Real Estate", city="Mumbai", lat=19.0760, lng=72.8777,
         bio="Commercial leasing for co-working operators in the western suburbs.", goal="clients",
         looking=["Startups", "Investors"], interests=["B2B Sales"], size="11-50", founded="2013"),
    dict(first="Divya", last="Narayan", company="Greenleaf Diagnostics", role="Founder", industry="Healthcare", city="Bengaluru", lat=12.9716, lng=77.5946,
         bio="Home sample collection and lab tests for corporates.", goal="clients",
         looking=["Tech Companies", "Healthcare"], interests=["B2B Sales", "SaaS Partnerships"], size="51-200", founded="2017"),
    dict(first="Imran", last="Qureshi", company="Saffron Route Exports", role="Proprietor", industry="Import/Export", city="Ahmedabad", lat=23.0225, lng=72.5714,
         bio="Spices and dry fruits export to the Gulf. Looking for reliable cold storage partners.", goal="vendors",
         looking=["Exporters", "Logistics"], interests=["Import/Export", "Raw Materials"], size="11-50", founded="2010"),
    dict(first="Priya", last="Iyengar", company="Quietform Design", role="Founder & Creative Director", industry="Marketing & Advertising", city="Bengaluru", lat=12.9352, lng=77.6245,
         bio="Brand identity and packaging for food and wellness startups.", goal="clients",
         looking=["Startups", "Food & Beverages"], interests=["B2B Sales"], size="1-10", founded="2022"),
    dict(first="Rohan", last="Deshpande", company="Voltline Energy", role="CEO", industry="Energy", city="Nagpur", lat=21.1458, lng=79.0882,
         bio="Rooftop solar EPC for factories and warehouses in central India.", goal="clients",
         looking=["Manufacturers", "Investors"], interests=["B2B Sales", "Fundraising"], size="51-200", founded="2015"),
    dict(first="Aisha", last="Khan", company="Mosaic Hospitality", role="Co-founder", industry="Hospitality", city="Lucknow", lat=26.8467, lng=80.9462,
         bio="Boutique heritage stays in Uttar Pradesh. Exploring a franchise model.", goal="investment",
         looking=["Investors", "Franchises"], interests=["Franchise Expansion", "Fundraising"], size="11-50", founded="2018"),
    dict(first="Siddharth", last="Jain", company="Ironbark Components", role="Managing Director", industry="Manufacturing", city="Coimbatore", lat=11.0168, lng=76.9558,
         bio="Precision pump components supplied to OEMs in India and Southeast Asia.", goal="vendors",
         looking=["Manufacturers", "Exporters"], interests=["Contract Manufacturing", "Raw Materials"], size="201-500", founded="2006"),
    dict(first="Neha", last="Agarwal", company="Kindred Care Homes", role="Founder", industry="Healthcare", city="Delhi", lat=28.6139, lng=77.2090,
         bio="Assisted living for seniors, three centres in NCR and growing.", goal="partnership",
         looking=["Healthcare", "Real Estate"], interests=["Joint Ventures"], size="51-200", founded="2016"),
    dict(first="Tejas", last="Shetty", company="Harbourline Software", role="CTO & Co-founder", industry="IT Services", city="Mangaluru", lat=12.9141, lng=74.8560,
         bio="Fleet-tracking SaaS for regional bus operators.", goal="clients",
         looking=["Logistics", "Government Bodies"], interests=["SaaS Partnerships", "B2B Sales"], size="11-50", founded="2019"),
    dict(first="Lakshmi", last="Venkatesh", company="Thread & Thimble Retail", role="Director", industry="Retail", city="Hyderabad", lat=17.3850, lng=78.4867,
         bio="Twelve ethnic-wear stores across Telangana; adding online wholesale.", goal="distribution",
         looking=["Manufacturers", "Distributors"], interests=["Product Distribution", "Franchise Expansion"], size="51-200", founded="2009"),
    dict(first="Manish", last="Thakur", company="Peakfield Capital", role="Managing Partner", industry="Finance", city="Mumbai", lat=18.9388, lng=72.8354,
         bio="Early-stage fund backing B2B founders outside the metros.", goal="investment",
         looking=["Startups", "Tech Companies"], interests=["Fundraising"], size="1-10", founded="2020"),
]


def _db_name(uri: str) -> str:
    # mongodb://host:port/dbname?opts  or  mongodb+srv://host/dbname?opts
    tail = uri.split("://", 1)[-1]
    path = tail.split("/", 1)[1] if "/" in tail else ""
    return path.split("?", 1)[0].strip()


def check_safe(uri: str) -> str:
    if os.environ.get("NODE_ENV", "").lower() == "production":
        sys.exit("Refusing: NODE_ENV is 'production'. Demo profiles are for local/staging only.")
    name = _db_name(uri)
    if not name:
        sys.exit("Refusing: MONGODB_URI has no database name. Use e.g. .../bsquare_demo")
    if not NON_PROD_DB.search(name):
        sys.exit(
            f"Refusing: database '{name}' does not look non-production "
            "(its name must contain demo, dev, test, staging, local or qa)."
        )
    return name


def build_documents(password_hash: str) -> list[dict]:
    from app.models.user import new_user_document

    now = datetime.utcnow()
    docs = []
    for i, p in enumerate(PROFILES):
        email = f"{p['first']}.{p['last']}@{DEMO_DOMAIN}".lower()
        created = now - timedelta(days=len(PROFILES) - i)
        docs.append(new_user_document(
            firstName=p["first"], lastName=p["last"], email=email, passwordHash=password_hash,
            verificationType="linkedin", verificationStatus="approved", membershipStatus="approved",
            businessName=p["company"], companyName=p["company"], founderName=f"{p['first']} {p['last']}",
            role=p["role"], roleTitle=p["role"], headline=f"{p['role']} at {p['company']}",
            industry=p["industry"], city=p["city"], bio=p["bio"], businessGoal=p["goal"],
            lookingFor=p["looking"], businessInterests=p["interests"], companySize=p["size"],
            yearFounded=p["founded"], latitude=p["lat"], longitude=p["lng"], locationEnabled=True,
            onboardingComplete=True, isActive=True, createdAt=created, updatedAt=created,
            **DEMO_MARKER,
        ))
    return docs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="actually write; without it this is a dry run")
    ap.add_argument("--remove", action="store_true", help="delete all demo profiles instead of adding them")
    args = ap.parse_args()

    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        sys.exit("Set MONGODB_URI to a local or staging database, e.g. mongodb://127.0.0.1:27017/bsquare_demo")
    name = check_safe(uri)

    from pymongo import MongoClient

    users = MongoClient(uri)[name].users

    if args.remove:
        count = users.count_documents(DEMO_MARKER)
        print(f"{count} demo profile(s) in '{name}'.")
        if args.yes and count:
            users.delete_many(DEMO_MARKER)
            print("Removed.")
        elif not args.yes:
            print("Dry run: pass --yes to remove them.")
        return 0

    password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
    from app.core.security import hash_password

    docs = build_documents(hash_password(password))
    existing = {d["email"] for d in users.find({"email": {"$in": [d["email"] for d in docs]}}, {"email": 1})}
    new_docs = [d for d in docs if d["email"] not in existing]
    print(f"Database '{name}': {len(new_docs)} to add, {len(existing)} already present.")
    for d in new_docs:
        print(f"  {d['firstName']} {d['lastName']:<12} {d['companyName']:<26} {d['city']}")
    if not args.yes:
        print("Dry run: pass --yes to write them.")
        return 0
    if not new_docs:
        print("Nothing to add; existing demo profiles keep their original password.")
        return 0
    users.insert_many(new_docs)
    print(f"Done. Sign in as any new profile with its email and password: {password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
