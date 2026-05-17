#!/usr/bin/env python3
"""
JOB SCRAPER v3 — Wallace's Job Search Tracker
==============================================
Sources: JSearch (LinkedIn/Indeed/Glassdoor), USAJobs, Greenhouse, Lever

Usage:
    python3 job_scraper.py              # Full run (all sources)
    python3 job_scraper.py --jsearch    # JSearch only
    python3 job_scraper.py --usajobs    # USAJobs only
    python3 job_scraper.py --careers    # Greenhouse + Lever only
    python3 job_scraper.py --csv        # Save to CSV instead of Google Sheets
    python3 job_scraper.py --reset      # Clear Sheet and start fresh
"""

import os, sys, json, hashlib, csv, re
from datetime import datetime, timedelta
from pathlib import Path
import urllib.request, urllib.parse, urllib.error, ssl

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------

RAPIDAPI_KEY     = os.environ.get("RAPIDAPI_KEY", "")
USAJOBS_API_KEY  = os.environ.get("USAJOBS_API_KEY", "")
USAJOBS_EMAIL    = os.environ.get("USAJOBS_EMAIL", "")
GOOGLE_SHEET_ID  = os.environ.get("GOOGLE_SHEET_ID", "")
GOOGLE_CREDS_PATH = os.environ.get("GOOGLE_CREDS_PATH", os.path.expanduser("~/.config/job_scraper_creds.json"))
CSV_OUTPUT_DIR = os.path.expanduser("~/Downloads")

# ---------------------------------------------------------------------------
# SEARCH STRATEGY
# ---------------------------------------------------------------------------

JSEARCH_QUERIES = [
    # --- Policy / Government / Municipal Finance ---
    "policy analyst San Francisco",
    "policy analyst Chicago",
    "public finance analyst San Francisco",
    "public finance analyst Chicago",
    "budget analyst San Francisco",
    "budget analyst Chicago",
    "economic development coordinator San Francisco",
    "economic development coordinator Chicago",
    "government relations associate San Francisco",
    "government relations associate Chicago",
    # --- Project Management / Cross-Functional Ops ---
    "project manager operations San Francisco",
    "project manager operations Chicago",
    "project coordinator San Francisco",
    "project coordinator Chicago",
    "program manager San Francisco",
    "program manager Chicago",
    "chief of staff San Francisco",
    "chief of staff Chicago",
    "business operations analyst San Francisco",
    "business operations analyst Chicago",
    "operations associate San Francisco",
    "operations associate Chicago",
    # --- Corporate Operations / Finance Ops ---
    "corporate operations analyst San Francisco",
    "corporate operations analyst Chicago",
    "finance operations analyst San Francisco",
    "finance operations analyst Chicago",
    "fund operations analyst San Francisco",
    "fund operations analyst Chicago",
    # --- Nonprofit / Foundation / Community Dev ---
    "nonprofit operations manager San Francisco",
    "nonprofit operations manager Chicago",
    "grants coordinator San Francisco",
    "grants coordinator Chicago",
    "foundation program associate San Francisco",
    "foundation program associate Chicago",
    "community development analyst Chicago",
    # --- Media / Production ---
    "production coordinator San Francisco",
    "production coordinator Chicago",
    "associate producer San Francisco",
    "associate producer Chicago",
    "media operations Chicago",
    # --- Hospitality Operations ---
    "hospitality operations manager San Francisco",
    "hospitality operations manager Chicago",
]

USAJOBS_QUERIES = [
    {"keyword": "budget analyst", "location": "San Francisco, California"},
    {"keyword": "budget analyst", "location": "Chicago, Illinois"},
    {"keyword": "management analyst", "location": "San Francisco, California"},
    {"keyword": "management analyst", "location": "Chicago, Illinois"},
    {"keyword": "program analyst", "location": "San Francisco, California"},
    {"keyword": "program analyst", "location": "Chicago, Illinois"},
    {"keyword": "economic development specialist", "location": "San Francisco, California"},
    {"keyword": "economic development specialist", "location": "Chicago, Illinois"},
    {"keyword": "grants management specialist", "location": "San Francisco, California"},
    {"keyword": "grants management specialist", "location": "Chicago, Illinois"},
    {"keyword": "public affairs specialist", "location": "San Francisco, California"},
    {"keyword": "public affairs specialist", "location": "Chicago, Illinois"},
]

# ---------------------------------------------------------------------------
# COMPANY CAREER BOARDS (no API keys needed)
# ---------------------------------------------------------------------------

GREENHOUSE_BOARDS = [
    # Fintech / Finance
    {"token": "stripe",            "name": "Stripe",              "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "gusto",             "name": "Gusto",               "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "sofi",              "name": "SoFi",                "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "coinbase",          "name": "Coinbase",            "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "marqeta",           "name": "Marqeta",             "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "rippling",          "name": "Rippling",            "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "amplitude",         "name": "Amplitude",           "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    # Tech Ops / Cross-functional
    {"token": "notion",            "name": "Notion",              "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "figma",             "name": "Figma",               "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "airtable",          "name": "Airtable",            "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "asana",             "name": "Asana",               "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "doordash",          "name": "DoorDash",            "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "flexport",          "name": "Flexport",            "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"token": "scaleai",           "name": "Scale AI",            "location_filter": ["san francisco", "sf", "chicago"]},
    {"token": "lyft",              "name": "Lyft",                "location_filter": ["san francisco", "sf", "chicago"]},
    {"token": "mongodb",           "name": "MongoDB",             "location_filter": ["san francisco", "sf", "chicago"]},
    {"token": "guidepoint",        "name": "Guidepoint",          "location_filter": ["san francisco", "sf", "chicago"]},
    # Chicago-based
    {"token": "tempuslabs",        "name": "Tempus",              "location_filter": ["chicago", "remote"]},
    {"token": "sproutsocial",      "name": "Sprout Social",       "location_filter": ["chicago", "remote"]},
    {"token": "groupon",           "name": "Groupon",             "location_filter": ["chicago", "remote"]},
    {"token": "braintree",         "name": "Braintree",           "location_filter": ["chicago", "sf", "san francisco", "remote"]},
    {"token": "energycx",          "name": "Energy CX",           "location_filter": ["chicago"]},
    # Media / Production
    {"token": "nbcuniversal",      "name": "NBCUniversal",        "location_filter": ["chicago", "san francisco", "sf", "remote"]},
    # Nonprofit / Policy
    {"token": "newamerica",        "name": "New America",         "location_filter": []},
]

LEVER_BOARDS = [
    # Fintech / Tech
    {"slug": "plaid",              "name": "Plaid",               "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"slug": "finix",              "name": "Finix",               "location_filter": ["san francisco", "sf", "chicago"]},
    {"slug": "anchorage",          "name": "Anchorage Digital",   "location_filter": ["san francisco", "sf", "chicago", "remote"]},
    {"slug": "sideinc",            "name": "Side (Real Estate)",  "location_filter": ["san francisco", "sf", "chicago"]},
    # Nonprofit / Foundation / Policy
    {"slug": "lever-for-change",   "name": "Lever for Change (MacArthur)", "location_filter": ["chicago", "remote"]},
    {"slug": "sierraclub",         "name": "Sierra Club",         "location_filter": ["san francisco", "sf", "chicago", "oakland", "remote"]},
    {"slug": "cdcfoundation",      "name": "CDC Foundation",      "location_filter": ["chicago", "remote"]},
    {"slug": "standtogether",      "name": "Stand Together",      "location_filter": ["chicago", "remote"]},
    {"slug": "hungerfreeamerica",  "name": "Hunger Free America", "location_filter": ["chicago", "remote"]},
    {"slug": "sfmoma",             "name": "SFMOMA",              "location_filter": ["san francisco", "sf"]},
    {"slug": "nfx",                "name": "NFX (VC)",            "location_filter": ["san francisco", "sf", "bay area"]},
]

# ---------------------------------------------------------------------------
# MATCH SCORING — Category-based, weighted to current search priorities
# ---------------------------------------------------------------------------

SCORING_CATEGORIES = {
    "Policy/Gov": {
        "weight": 5,
        "keywords": ["policy analyst", "public policy", "municipal finance", "public finance",
                     "budget analyst", "fiscal analyst", "government finance",
                     "economic development", "city planning", "public sector",
                     "government relations", "public affairs", "intergovernmental",
                     "capital improvement", "legislative", "regulatory affairs"],
    },
    "Project Mgmt": {
        "weight": 5,
        "keywords": ["project manager", "project coordinator", "program manager",
                     "program coordinator", "PMO", "project management",
                     "program management", "implementation manager",
                     "initiative lead", "workstream lead"],
    },
    "Cross-Functional": {
        "weight": 5,
        "keywords": ["chief of staff", "business operations", "strategic operations",
                     "executive operations", "office of the CEO", "corporate operations",
                     "operations associate", "operations analyst", "operations coordinator",
                     "business analyst"],
    },
    "Nonprofit/Foundation": {
        "weight": 4,
        "keywords": ["nonprofit", "non-profit", "foundation", "endowment", "philanthropy",
                     "grant analyst", "grants coordinator", "grants management",
                     "development operations", "impact investing", "social impact",
                     "community development", "community finance", "fundraising operations",
                     "donor relations", "program associate"],
    },
    "Media/Production": {
        "weight": 4,
        "keywords": ["production coordinator", "associate producer", "production manager",
                     "broadcast operations", "media operations", "production associate",
                     "segment producer", "field producer", "line producer",
                     "content operations", "studio operations", "post-production"],
    },
    "Corp Finance Ops": {
        "weight": 3,
        "keywords": ["finance operations", "fund operations", "fund accounting",
                     "capital calls", "financial reporting", "investor reporting",
                     "treasury operations", "fund administration", "financial operations",
                     "accounts payable", "accounts receivable", "FP&A"],
    },
    "Hospitality Ops": {
        "weight": 3,
        "keywords": ["hospitality operations", "hotel operations", "guest experience",
                     "luxury hospitality", "food and beverage", "F&B operations",
                     "concierge", "front office manager", "rooms division",
                     "resort operations", "fine dining", "restaurant operations"],
    },
    "General Fit": {
        "weight": 1,
        "keywords": ["analyst", "finance", "operations", "reporting", "coordination",
                     "excel", "stakeholder", "cross-functional", "onboarding",
                     "compliance", "due diligence"],
    },
}

# Hard negatives: roles that are clearly wrong
NEGATIVE_TITLE_KEYWORDS = [
    "software engineer", "developer", "data engineer", "machine learning",
    "nursing", "nurse", "physician", "medical", "clinical",
    "CDL", "truck driver", "warehouse", "retail associate", "cashier",
    "barista", "janitor", "custodian", "security guard",
    "senior director", "senior vice president", "SVP", "managing director",
    "principal engineer", "staff engineer",
    # Senior wealth management roles
    "senior wealth", "senior private wealth", "senior family office",
    "senior relationship manager", "senior portfolio manager",
    "vice president wealth", "VP wealth",
]

# If these appear in description, mild penalty (signals it's too senior/wrong)
NEGATIVE_DESC_KEYWORDS = [
    "15+ years", "15 years of experience", "20+ years",
    "CPA required", "JD required", "PhD required",
    "licensed attorney", "board certified",
]

# ---------------------------------------------------------------------------
# LOCATION FILTER
# ---------------------------------------------------------------------------

ALLOWED_LOCATIONS = [
    # Bay Area
    "san francisco", "sf", "bay area",
    "oakland", "berkeley", "san mateo", "redwood city", "palo alto",
    "mountain view", "menlo park", "sunnyvale", "santa clara", "san jose",
    "south san francisco", "daly city", "mill valley", "sausalito",
    "walnut creek", "emeryville", "alameda", "fremont", "hayward",
    # Chicago area
    "chicago", "evanston", "oak park", "skokie", "naperville",
    "schaumburg", "oak brook", "deerfield", "lake forest",
    "wilmette", "winnetka", "highland park", "northbrook",
    "illinois",
    # General
    "remote", "california",
]

# ---------------------------------------------------------------------------
# SHEET LAYOUT
# ---------------------------------------------------------------------------

HEADER = ["Match", "Fit", "Role", "Company", "Location", "Link",
          "Posted", "Source", "Status", "job_id"]

COL_WIDTHS = {0:60, 1:180, 2:320, 3:200, 4:160, 5:320, 6:100, 7:100, 8:100, 9:1}

# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

ssl_ctx = ssl.create_default_context()

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

def make_job_id(title, company, url):
    raw = f"{title.lower().strip()}|{company.lower().strip()}|{url.strip()}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]

def location_matches(location_str, filters):
    if not filters: return True
    loc = (location_str or "").lower()
    return any(f.lower() in loc for f in filters)

def calculate_match(title, description):
    """
    Category-based scoring. Returns (score 0-100, list of matched category names).
    Title matches count double. Negative signals subtract.
    """
    title_lower = title.lower()
    desc_lower = description.lower()
    full_text = f"{title_lower} {desc_lower}"

    total_score = 0
    max_possible = 0
    matched_cats = []

    for cat_name, cat in SCORING_CATEGORIES.items():
        max_possible += cat["weight"] * 2  # theoretical max (title + desc match)
        cat_score = 0

        for kw in cat["keywords"]:
            kw_lower = kw.lower()
            if kw_lower in title_lower:
                cat_score = cat["weight"] * 2  # title match = 2x
                break
            elif kw_lower in desc_lower:
                cat_score = max(cat_score, cat["weight"])  # desc match = 1x

        if cat_score > 0:
            total_score += cat_score
            if cat_name != "General Fit":  # Don't clutter tags with generic matches
                matched_cats.append(cat_name)

    # Negative signals
    for neg in NEGATIVE_TITLE_KEYWORDS:
        if neg.lower() in title_lower:
            total_score -= 8
            break

    for neg in NEGATIVE_DESC_KEYWORDS:
        if neg.lower() in desc_lower:
            total_score -= 2

    # Normalize to 0-100
    score = max(0, min(100, round((total_score / max_possible) * 100)))

    return score, matched_cats


# ---------------------------------------------------------------------------
# SOURCES (same fetch functions, updated to use new scoring)
# ---------------------------------------------------------------------------

def fetch_jsearch(query, page=1):
    if RAPIDAPI_KEY == "YOUR_RAPIDAPI_KEY_HERE":
        log("  SKIP: No RapidAPI key."); return []
    params = urllib.parse.urlencode({"query": query, "page": str(page), "num_pages": "1", "date_posted": "week"})
    req = urllib.request.Request(f"https://jsearch.p.rapidapi.com/search?{params}",
        headers={"X-RapidAPI-Key": RAPIDAPI_KEY, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"})
    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            jobs = []
            for item in data.get("data", []):
                desc = item.get("job_description", "") or ""
                title = item.get("job_title", "Unknown")
                company = item.get("employer_name", "Unknown")
                city = item.get("job_city", "") or ""
                state = item.get("job_state", "") or ""
                score, tags = calculate_match(title, desc)
                jobs.append({"source": "JSearch", "title": title, "company": company,
                    "location": city or state,
                    "address": f"{city}, {state}" if city and state else city or state,
                    "date_posted": (item.get("job_posted_at_datetime_utc") or "")[:10],
                    "url": item.get("job_apply_link", "") or item.get("job_google_link", ""),
                    "match_score": score, "fit_tags": ", ".join(tags),
                    "job_id": make_job_id(title, company, item.get("job_apply_link", "") or "")})
            return jobs
    except urllib.error.HTTPError as e:
        if e.code in (429, 403):
            log("  JSearch quota exhausted for the month. Skipping.")
            return "QUOTA_HIT"
        log(f"  JSearch error: {e.code}"); return []
    except Exception as e:
        log(f"  JSearch error: {e}"); return []


def fetch_usajobs(keyword, location):
    if USAJOBS_API_KEY == "YOUR_USAJOBS_KEY_HERE":
        log("  SKIP: No USAJobs key."); return []
    params = urllib.parse.urlencode({"Keyword": keyword, "LocationName": location, "ResultsPerPage": "25", "DatePosted": "7"})
    req = urllib.request.Request(f"https://data.usajobs.gov/api/search?{params}",
        headers={"Authorization-Key": USAJOBS_API_KEY, "User-Agent": USAJOBS_EMAIL, "Host": "data.usajobs.gov"})
    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            jobs = []
            for item in data.get("SearchResult", {}).get("SearchResultItems", []):
                m = item.get("MatchedObjectDescriptor", {})
                title = m.get("PositionTitle", "Unknown")
                company = m.get("OrganizationName", "US Government")
                desc = m.get("QualificationSummary", "") or ""
                apply_url = m.get("PositionURI", "")
                locs = m.get("PositionLocation", [])
                loc_str = locs[0].get("LocationName", "") if locs else ""
                salary = m.get("PositionRemuneration", [])
                sal = ""
                if salary:
                    s = salary[0]
                    sal = f" ${s.get('MinimumRange','')}-${s.get('MaximumRange','')}"
                score, tags = calculate_match(title, desc)
                jobs.append({"source": "USAJobs", "title": f"{title}{sal}", "company": company,
                    "location": loc_str, "address": loc_str,
                    "date_posted": m.get("PublicationStartDate", "")[:10],
                    "url": apply_url, "match_score": score, "fit_tags": ", ".join(tags),
                    "job_id": make_job_id(title, company, apply_url)})
            return jobs
    except Exception as e:
        log(f"  USAJobs error: {e}"); return []


def fetch_greenhouse(board_token, company_name, location_filter):
    url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            jobs = []
            for item in data.get("jobs", []):
                title = item.get("title", "Unknown")
                loc = item.get("location", {}).get("name", "")
                if not location_matches(loc, location_filter): continue
                desc_html = item.get("content", "") or ""
                desc = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', desc_html)).strip()
                apply_url = item.get("absolute_url", "")
                score, tags = calculate_match(title, desc)
                jobs.append({"source": "Greenhouse", "title": title, "company": company_name,
                    "location": loc, "address": loc,
                    "date_posted": (item.get("updated_at") or "")[:10],
                    "url": apply_url, "match_score": score, "fit_tags": ", ".join(tags),
                    "job_id": make_job_id(title, company_name, apply_url)})
            return jobs
    except urllib.error.HTTPError as e:
        if e.code == 404: log(f"    '{board_token}' not found.")
        else: log(f"    Greenhouse error: {e.code}")
        return []
    except Exception as e:
        log(f"    Greenhouse error: {e}"); return []


def fetch_lever(company_slug, company_name, location_filter):
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            if not isinstance(data, list): return []
            jobs = []
            for item in data:
                title = item.get("text", "Unknown")
                loc = item.get("categories", {}).get("location", "")
                if not location_matches(loc, location_filter): continue
                desc = f"{item.get('descriptionPlain', '')} {item.get('additionalPlain', '')}".strip()
                created = item.get("createdAt", 0)
                date_str = datetime.fromtimestamp(created / 1000).strftime("%Y-%m-%d") if created else ""
                apply_url = item.get("hostedUrl", "")
                score, tags = calculate_match(title, desc)
                jobs.append({"source": "Lever", "title": title, "company": company_name,
                    "location": loc, "address": loc,
                    "date_posted": date_str, "url": apply_url,
                    "match_score": score, "fit_tags": ", ".join(tags),
                    "job_id": make_job_id(title, company_name, apply_url)})
            return jobs
    except urllib.error.HTTPError as e:
        if e.code == 404: log(f"    '{company_slug}' not found.")
        else: log(f"    Lever error: {e.code}")
        return []
    except Exception as e:
        log(f"    Lever error: {e}"); return []


# ---------------------------------------------------------------------------
# SOURCE: The Muse (free, no API key, no limits)
# ---------------------------------------------------------------------------

MUSE_CATEGORIES = [
    "Finance", "Operations", "Project Management",
    "Nonprofit", "Government", "Hospitality",
]

MUSE_LOCATIONS = [
    "San Francisco, CA", "Chicago, IL",
]

def fetch_muse(category, location):
    """Fetch jobs from The Muse API. Completely free, no key needed."""
    params = urllib.parse.urlencode({
        "category": category,
        "location": location,
        "page": "0",
    })
    url = f"https://www.themuse.com/api/public/jobs?{params}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"})

    try:
        with urllib.request.urlopen(req, context=ssl_ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            jobs = []
            for item in data.get("results", []):
                title = item.get("name", "Unknown")
                company = item.get("company", {}).get("name", "Unknown")
                locs = item.get("locations", [])
                loc_str = locs[0].get("name", "") if locs else ""
                desc = item.get("contents", "") or ""
                desc = re.sub(r'<[^>]+>', ' ', desc)
                desc = re.sub(r'\s+', ' ', desc).strip()
                pub_date = (item.get("publication_date") or "")[:10]
                apply_url = item.get("refs", {}).get("landing_page", "")

                score, tags = calculate_match(title, desc)
                jobs.append({"source": "Muse", "title": title, "company": company,
                    "location": loc_str, "address": loc_str,
                    "date_posted": pub_date, "url": apply_url,
                    "match_score": score, "fit_tags": ", ".join(tags),
                    "job_id": make_job_id(title, company, apply_url)})
            return jobs
    except Exception as e:
        log(f"    Muse error: {e}"); return []


# ---------------------------------------------------------------------------
# SOURCE: Workday Career Sites (S&P 500 / large companies, free, no key)
# ---------------------------------------------------------------------------
# Workday has a public JSON endpoint that career pages call.
# Format: POST to https://{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs
# Some URLs may be wrong (companies change them). The script handles errors.

WORKDAY_BOARDS = [
    # --- Chicago HQ / major office ---
    {"tenant": "boeingexternal",   "wd": "1", "site": "SeekBoeingJobs",       "name": "Boeing"},
    {"tenant": "mcdonalds",        "wd": "1", "site": "Ext_Careers",          "name": "McDonald's"},
    {"tenant": "abbottglobal",     "wd": "5", "site": "AbbottCareers",        "name": "Abbott"},
    {"tenant": "kraftheinz",       "wd": "1", "site": "KraftHeinz",           "name": "Kraft Heinz"},
    {"tenant": "ual",              "wd": "5", "site": "External",             "name": "United Airlines"},
    {"tenant": "morningstar",      "wd": "5", "site": "US",                   "name": "Morningstar"},
    {"tenant": "northerntrust",    "wd": "5", "site": "northerntrust",        "name": "Northern Trust"},
    {"tenant": "allstate",         "wd": "5", "site": "Allstate_Careers",     "name": "Allstate"},
    {"tenant": "transunion",       "wd": "5", "site": "TransUnion",           "name": "TransUnion"},
    {"tenant": "exelonenergy",     "wd": "5", "site": "Exelon_External",      "name": "Exelon"},
    {"tenant": "baaborext",        "wd": "1", "site": "search",               "name": "Baxter"},
    {"tenant": "caborext",         "wd": "5", "site": "CME_External",         "name": "CME Group"},
    # --- San Francisco HQ / major office ---
    {"tenant": "salesforce",       "wd": "12", "site": "External_Career_Site", "name": "Salesforce"},
    {"tenant": "wf",               "wd": "5", "site": "WellsFargoJobs",       "name": "Wells Fargo"},
    {"tenant": "schwab",           "wd": "1", "site": "SchwabCareers",        "name": "Charles Schwab"},
    {"tenant": "visa",             "wd": "12", "site": "Visa_Careers",        "name": "Visa"},
    {"tenant": "gapinc",           "wd": "5", "site": "gapincareers",         "name": "Gap Inc"},
    {"tenant": "mckaborext",       "wd": "3", "site": "McKesson_Careers",     "name": "McKesson"},
    {"tenant": "levistaussco",     "wd": "5", "site": "LeviStrauss",          "name": "Levi Strauss"},
    {"tenant": "uber",             "wd": "5", "site": "Uber_Careers",         "name": "Uber"},
    # --- Both cities ---
    {"tenant": "jpmchase",         "wd": "5", "site": "JPMorgan_Careers",     "name": "JPMorgan Chase"},
    {"tenant": "caborext",         "wd": "5", "site": "BankofAmerica",        "name": "Bank of America"},
    {"tenant": "deloitteus",       "wd": "1", "site": "Deloitte_Careers",     "name": "Deloitte"},
    {"tenant": "accenturefederal", "wd": "5", "site": "Accenture_Careers",    "name": "Accenture"},
    {"tenant": "hilton",           "wd": "5", "site": "Hilton_Careers",       "name": "Hilton"},
    {"tenant": "hyatt",            "wd": "5", "site": "Hyatt_Careers",        "name": "Hyatt"},
]

# Search terms to use within each Workday board
WORKDAY_SEARCHES = ["operations analyst", "project manager", "policy analyst",
                    "budget analyst", "program manager", "finance operations"]

def fetch_workday(tenant, wd_num, site, company_name):
    """Fetch jobs from a Workday career site's public API."""
    base = f"https://{tenant}.wd{wd_num}.myworkdayjobs.com"
    api_url = f"{base}/wday/cxs/{tenant}/{site}/jobs"

    all_results = []
    for search_term in WORKDAY_SEARCHES:
        payload = json.dumps({
            "limit": 20,
            "offset": 0,
            "searchText": search_term,
        }).encode("utf-8")

        req = urllib.request.Request(api_url, data=payload, headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0",
        })

        try:
            with urllib.request.urlopen(req, context=ssl_ctx, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                for item in data.get("jobPostings", []):
                    title = item.get("title", "Unknown")
                    loc = item.get("locationsText", "") or ""
                    # Only keep SF/Chicago area
                    if not location_matches(loc, ALLOWED_LOCATIONS):
                        continue
                    posted = item.get("postedOn", "")[:10] if item.get("postedOn") else ""
                    ext_path = item.get("externalPath", "")
                    apply_url = f"{base}/en-US/{site}/job/{ext_path}" if ext_path else ""
                    # Get bullet fields for extra info
                    bullets = " ".join(item.get("bulletFields", []))
                    score, tags = calculate_match(title, bullets)
                    all_results.append({"source": "Workday", "title": title,
                        "company": company_name, "location": loc, "address": loc,
                        "date_posted": posted, "url": apply_url,
                        "match_score": score, "fit_tags": ", ".join(tags),
                        "job_id": make_job_id(title, company_name, apply_url)})
        except:
            pass  # Silently skip failed searches (wrong URL, timeout, etc.)

    return all_results


# ---------------------------------------------------------------------------
# DEDUP
# ---------------------------------------------------------------------------

def load_existing_ids():
    ids = set()
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        if os.path.exists(GOOGLE_CREDS_PATH) and GOOGLE_SHEET_ID != "YOUR_GOOGLE_SHEET_ID_HERE":
            creds = Credentials.from_service_account_file(GOOGLE_CREDS_PATH,
                scopes=["https://www.googleapis.com/auth/spreadsheets","https://www.googleapis.com/auth/drive"])
            ws = gspread.authorize(creds).open_by_key(GOOGLE_SHEET_ID).sheet1
            rows = ws.get_all_values()
            if len(rows) > 1 and "job_id" in rows[0]:
                id_col = rows[0].index("job_id")
                for row in rows[1:]:
                    if len(row) > id_col and row[id_col]: ids.add(row[id_col])
            log(f"Loaded {len(ids)} existing job IDs from Sheets")
            return ids, "sheets"
    except Exception as e:
        log(f"Sheets not available ({e}). Using CSV.")
    csv_path = os.path.join(CSV_OUTPUT_DIR, "job_tracker.csv")
    if os.path.exists(csv_path):
        with open(csv_path, "r") as f:
            for row in csv.DictReader(f):
                if row.get("job_id"): ids.add(row["job_id"])
        log(f"Loaded {len(ids)} existing job IDs from CSV")
    return ids, "csv"


# ---------------------------------------------------------------------------
# GOOGLE SHEETS
# ---------------------------------------------------------------------------

def format_sheet(ws, sh):
    try:
        requests = []
        for col_idx, width in COL_WIDTHS.items():
            requests.append({"updateDimensionProperties": {
                "range": {"sheetId": ws.id, "dimension": "COLUMNS", "startIndex": col_idx, "endIndex": col_idx+1},
                "properties": {"pixelSize": width}, "fields": "pixelSize"}})

        # Header: dark bg, white bold
        requests.append({"repeatCell": {
            "range": {"sheetId": ws.id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 10},
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": 0.16, "green": 0.16, "blue": 0.2},
                "textFormat": {"bold": True, "fontSize": 10, "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
                "horizontalAlignment": "CENTER"}},
            "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"}})

        # Center: Match, Posted, Source
        for col in [0, 6, 7]:
            requests.append({"repeatCell": {
                "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": col, "endColumnIndex": col+1},
                "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
                "fields": "userEnteredFormat(horizontalAlignment)"}})

        # Fit tags column: smaller font, gray
        requests.append({"repeatCell": {
            "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": 1, "endColumnIndex": 2},
            "cell": {"userEnteredFormat": {
                "textFormat": {"fontSize": 9, "foregroundColor": {"red": 0.35, "green": 0.35, "blue": 0.45}}}},
            "fields": "userEnteredFormat(textFormat)"}})

        # Sort by Match desc
        requests.append({"sortRange": {
            "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 10},
            "sortSpecs": [{"dimensionIndex": 0, "sortOrder": "DESCENDING"}]}})

        # Freeze header
        requests.append({"updateSheetProperties": {
            "properties": {"sheetId": ws.id, "gridProperties": {"frozenRowCount": 1}},
            "fields": "gridProperties.frozenRowCount"}})

        sh.batch_update({"requests": requests})
        log("Applied formatting")
    except Exception as e:
        log(f"Formatting warning: {e}")


def save_to_sheets(new_jobs, force_reset=False):
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        creds = Credentials.from_service_account_file(GOOGLE_CREDS_PATH,
            scopes=["https://www.googleapis.com/auth/spreadsheets","https://www.googleapis.com/auth/drive"])
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(GOOGLE_SHEET_ID)
        ws = sh.sheet1

        if force_reset:
            ws.clear()
            log("Cleared sheet")

        existing = ws.get_all_values()
        has_header = len(existing) > 0 and existing[0] == HEADER

        if not has_header:
            ws.update("A1:J1", [HEADER])
            next_row = max(len(existing) + 1, 2)
        else:
            next_row = len(existing) + 1

        rows = []
        for job in new_jobs:
            rows.append([
                job["match_score"], job["fit_tags"], job["title"], job["company"],
                job["location"], job["url"], job["date_posted"], job["source"],
                "", job["job_id"],
            ])

        if rows:
            end_row = next_row + len(rows) - 1
            ws.update(f"A{next_row}:J{end_row}", rows)

        format_sheet(ws, sh)
        log(f"Added {len(new_jobs)} jobs to Sheets")
        return True
    except Exception as e:
        log(f"Sheets save failed: {e}")
        return False


def save_to_csv(new_jobs, append=True):
    csv_path = os.path.join(CSV_OUTPUT_DIR, "job_tracker.csv")
    file_exists = os.path.exists(csv_path) and append
    with open(csv_path, "a" if file_exists else "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists: writer.writerow(HEADER)
        for job in new_jobs:
            writer.writerow([job["match_score"], job["fit_tags"], job["title"], job["company"],
                job["location"], job["url"], job["date_posted"], job["source"], "", job["job_id"]])
    log(f"Saved {len(new_jobs)} jobs to {csv_path}")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    csv_only = "--csv" in sys.argv
    jsearch_only = "--jsearch" in sys.argv
    usajobs_only = "--usajobs" in sys.argv
    careers_only = "--careers" in sys.argv
    reset_sheet = "--reset" in sys.argv
    run_all = not jsearch_only and not usajobs_only and not careers_only

    print("=" * 60)
    print("  JOB SCRAPER v3 — Wallace's Job Search Tracker")
    print(f"  {datetime.now().strftime('%B %d, %Y at %I:%M %p')}")
    print("=" * 60 + "\n")

    all_jobs = []

    if run_all or jsearch_only:
        log("Searching JSearch (LinkedIn/Indeed/Glassdoor)...")
        jsearch_active = True
        for i, query in enumerate(JSEARCH_QUERIES):
            if not jsearch_active: break
            log(f"  [{i+1}/{len(JSEARCH_QUERIES)}] \"{query}\"")
            results = fetch_jsearch(query)
            if results == "QUOTA_HIT":
                log("  Monthly quota hit. Skipping remaining JSearch queries.")
                log("  (Resets next month. Other sources still running.)")
                jsearch_active = False
                continue
            if results: log(f"    Found {len(results)} listings")
            if results and results != "QUOTA_HIT":
                all_jobs.extend(results)
            if RAPIDAPI_KEY != "YOUR_RAPIDAPI_KEY_HERE":
                import time; time.sleep(1)
        print()

    if run_all or usajobs_only:
        log("Searching USAJobs.gov...")
        for i, q in enumerate(USAJOBS_QUERIES):
            log(f"  [{i+1}/{len(USAJOBS_QUERIES)}] \"{q['keyword']}\"")
            results = fetch_usajobs(q["keyword"], q["location"])
            if results: log(f"    Found {len(results)} listings")
            all_jobs.extend(results)
        print()

    if run_all or careers_only:
        log("Searching Greenhouse boards...")
        for i, board in enumerate(GREENHOUSE_BOARDS):
            log(f"  [{i+1}/{len(GREENHOUSE_BOARDS)}] {board['name']}")
            results = fetch_greenhouse(board["token"], board["name"], board["location_filter"])
            if results: log(f"    Found {len(results)} SF-area listings")
            all_jobs.extend(results)
            import time; time.sleep(0.5)
        print()

        log("Searching Lever boards...")
        for i, board in enumerate(LEVER_BOARDS):
            log(f"  [{i+1}/{len(LEVER_BOARDS)}] {board['name']}")
            results = fetch_lever(board["slug"], board["name"], board["location_filter"])
            if results: log(f"    Found {len(results)} SF-area listings")
            all_jobs.extend(results)
            import time; time.sleep(0.5)
        print()

    # --- The Muse (always runs, free, no key, no limits) ---
    if run_all or careers_only:
        log("Searching The Muse (free, no limits)...")
        muse_count = 0
        for cat in MUSE_CATEGORIES:
            for loc in MUSE_LOCATIONS:
                results = fetch_muse(cat, loc)
                if results:
                    muse_count += len(results)
                    all_jobs.extend(results)
                import time; time.sleep(0.3)
        if muse_count: log(f"  Found {muse_count} total Muse listings")
        print()

    # --- Workday (S&P 500 career sites, free, no key) ---
    if run_all or careers_only:
        log(f"Searching Workday career sites ({len(WORKDAY_BOARDS)} companies)...")
        workday_total = 0
        for i, board in enumerate(WORKDAY_BOARDS):
            results = fetch_workday(board["tenant"], board["wd"], board["site"], board["name"])
            if results:
                log(f"  {board['name']}: {len(results)} matching listings")
                workday_total += len(results)
                all_jobs.extend(results)
        if workday_total:
            log(f"  Total from Workday: {workday_total}")
        else:
            log("  No Workday matches (some URLs may need updating)")
        print()

    if not all_jobs:
        log("No jobs found."); return

    # Dedup within run
    seen = {}
    unique_jobs = []
    for job in all_jobs:
        if job["job_id"] not in seen:
            seen[job["job_id"]] = True
            unique_jobs.append(job)
    log(f"Found {len(unique_jobs)} unique (removed {len(all_jobs)-len(unique_jobs)} dupes)")

    # Location filter
    if ALLOWED_LOCATIONS:
        before = len(unique_jobs)
        unique_jobs = [j for j in unique_jobs if location_matches(j.get("location", ""), ALLOWED_LOCATIONS)]
        dropped = before - len(unique_jobs)
        if dropped: log(f"Dropped {dropped} outside target areas")

    # Date filter: drop anything older than 14 days
    cutoff = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
    before = len(unique_jobs)
    unique_jobs = [j for j in unique_jobs if (j.get("date_posted", "") >= cutoff or not j.get("date_posted", ""))]
    stale = before - len(unique_jobs)
    if stale: log(f"Dropped {stale} stale listings (older than 14 days)")

    # Filter against existing
    existing_ids, _ = load_existing_ids()
    new_jobs = [j for j in unique_jobs if j["job_id"] not in existing_ids]
    log(f"After dedup: {len(new_jobs)} NEW (tracking {len(existing_ids)} existing)")

    if not new_jobs:
        log("No new listings."); return

    # Sort by score, drop anything at 0
    new_jobs.sort(key=lambda x: x["match_score"], reverse=True)
    scored = [j for j in new_jobs if j["match_score"] > 0]
    unscored = len(new_jobs) - len(scored)

    # Save
    jobs_to_save = scored if scored else new_jobs
    saved = False
    if not csv_only:
        saved = save_to_sheets(jobs_to_save, force_reset=reset_sheet)
    if csv_only or not saved:
        save_to_csv(jobs_to_save)

    # Summary
    print(f"\n{'-'*60}")
    print(f"  TOP MATCHES ({len(scored)} scored, {unscored} filtered at 0%):")
    print(f"{'-'*60}")
    for job in scored[:15]:
        tags = f" [{job['fit_tags']}]" if job["fit_tags"] else ""
        print(f"  {job['match_score']:3d}%{tags}")
        print(f"      {job['title']}")
        print(f"      {job['company']} | {job['location']}")
        print(f"      {job['url'][:80]}\n")

    sources = sorted(set(j["source"] for j in new_jobs))
    print(f"Total: {len(scored)} scored + {unscored} filtered | Sources: {', '.join(sources)}")
    print(f"Saved to: {'Google Sheets' if saved else '~/Downloads/job_tracker.csv'}\n")

if __name__ == "__main__":
    main()
