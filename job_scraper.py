#!/usr/bin/env python3
"""
Multi-source job aggregator. Pulls from JSearch, USAJobs, Greenhouse, Lever,
The Muse, and Workday career sites. Scores against a configurable profile,
deduplicates, and syncs to Google Sheets or CSV.
"""

import os, sys, json, hashlib, csv, re
from datetime import datetime, timedelta
import urllib.request, urllib.parse, urllib.error, ssl


RAPIDAPI_KEY     = os.environ.get("RAPIDAPI_KEY", "")
USAJOBS_API_KEY  = os.environ.get("USAJOBS_API_KEY", "")
USAJOBS_EMAIL    = os.environ.get("USAJOBS_EMAIL", "")
GOOGLE_SHEET_ID  = os.environ.get("GOOGLE_SHEET_ID", "")
GOOGLE_CREDS_PATH = os.environ.get("GOOGLE_CREDS_PATH", os.path.expanduser("~/.config/job_scraper_creds.json"))
CSV_OUTPUT_DIR = os.path.expanduser("~/Downloads")


JSEARCH_QUERIES = [
    "operations analyst San Francisco",
    "project manager Chicago",
    "finance operations analyst New York",
]

USAJOBS_QUERIES = [
    {"keyword": "management analyst", "location": "San Francisco, California"},
    {"keyword": "program analyst", "location": "Chicago, Illinois"},
]

GREENHOUSE_BOARDS = [
    {"token": "stripe",    "name": "Stripe",    "location_filter": ["san francisco", "sf", "remote"]},
    {"token": "notion",    "name": "Notion",    "location_filter": ["san francisco", "sf", "remote"]},
    {"token": "figma",     "name": "Figma",     "location_filter": ["san francisco", "sf", "remote"]},
]

LEVER_BOARDS = [
    {"slug": "plaid",      "name": "Plaid",     "location_filter": ["san francisco", "sf", "remote"]},
]


SCORING_CATEGORIES = {
    "Policy/Gov":       {"weight": 5, "keywords": [
        "policy analyst", "public policy", "municipal finance", "budget analyst",
        "government finance", "economic development", "public sector", "regulatory affairs"]},
    "Project Mgmt":     {"weight": 5, "keywords": [
        "project manager", "program manager", "project coordinator",
        "program coordinator", "PMO", "implementation manager"]},
    "Cross-Functional": {"weight": 5, "keywords": [
        "chief of staff", "business operations", "strategic operations",
        "operations analyst", "operations associate", "business analyst"]},
    "Finance Ops":      {"weight": 3, "keywords": [
        "finance operations", "fund operations", "fund accounting",
        "financial reporting", "treasury operations", "FP&A"]},
    "General Fit":      {"weight": 1, "keywords": [
        "analyst", "finance", "operations", "reporting", "coordination",
        "compliance", "due diligence"]},
}

NEGATIVE_TITLE_KEYWORDS = [
    "software engineer", "developer", "data engineer", "machine learning",
    "nursing", "nurse", "physician", "medical", "clinical",
    "CDL", "truck driver", "warehouse", "retail associate", "cashier",
    "senior director", "senior vice president", "SVP", "managing director",
    "principal engineer", "staff engineer",
]

NEGATIVE_DESC_KEYWORDS = [
    "15+ years", "20+ years", "CPA required", "JD required", "PhD required",
    "licensed attorney", "board certified",
]


ALLOWED_LOCATIONS = [
    "san francisco", "sf", "bay area", "oakland", "san mateo", "palo alto",
    "mountain view", "san jose", "remote", "california",
]


HEADER = ["Match", "Fit", "Role", "Company", "Location", "Link",
          "Posted", "Source", "Status", "job_id"]

COL_WIDTHS = {0:60, 1:180, 2:320, 3:200, 4:160, 5:320, 6:100, 7:100, 8:100, 9:1}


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
    title_lower = title.lower()
    desc_lower = description.lower()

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
            if cat_name != "General Fit":
                matched_cats.append(cat_name)

    for neg in NEGATIVE_TITLE_KEYWORDS:
        if neg.lower() in title_lower:
            total_score -= 8
            break

    for neg in NEGATIVE_DESC_KEYWORDS:
        if neg.lower() in desc_lower:
            total_score -= 2

    score = max(0, min(100, round((total_score / max_possible) * 100)))

    return score, matched_cats


def fetch_jsearch(query, page=1):
    if not RAPIDAPI_KEY:
        return []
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
    if not USAJOBS_API_KEY:
        return []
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


MUSE_CATEGORIES = ["Finance", "Operations", "Project Management"]

MUSE_LOCATIONS = ["San Francisco, CA"]

def fetch_muse(category, location):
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


WORKDAY_BOARDS = [
    {"tenant": "salesforce",   "wd": "12", "site": "External_Career_Site", "name": "Salesforce"},
    {"tenant": "wf",           "wd": "5",  "site": "WellsFargoJobs",      "name": "Wells Fargo"},
    {"tenant": "visa",         "wd": "12", "site": "Visa_Careers",         "name": "Visa"},
]

WORKDAY_SEARCHES = ["operations analyst", "project manager", "finance operations"]

def fetch_workday(tenant, wd_num, site, company_name):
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
                    if not location_matches(loc, ALLOWED_LOCATIONS):
                        continue
                    posted = item.get("postedOn", "")[:10] if item.get("postedOn") else ""
                    ext_path = item.get("externalPath", "")
                    apply_url = f"{base}/en-US/{site}/job/{ext_path}" if ext_path else ""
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


def format_sheet(ws, sh):
    try:
        requests = []
        for col_idx, width in COL_WIDTHS.items():
            requests.append({"updateDimensionProperties": {
                "range": {"sheetId": ws.id, "dimension": "COLUMNS", "startIndex": col_idx, "endIndex": col_idx+1},
                "properties": {"pixelSize": width}, "fields": "pixelSize"}})

        requests.append({"repeatCell": {
            "range": {"sheetId": ws.id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 10},
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": 0.16, "green": 0.16, "blue": 0.2},
                "textFormat": {"bold": True, "fontSize": 10, "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
                "horizontalAlignment": "CENTER"}},
            "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"}})

        for col in [0, 6, 7]:
            requests.append({"repeatCell": {
                "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": col, "endColumnIndex": col+1},
                "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
                "fields": "userEnteredFormat(horizontalAlignment)"}})

        requests.append({"repeatCell": {
            "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": 1, "endColumnIndex": 2},
            "cell": {"userEnteredFormat": {
                "textFormat": {"fontSize": 9, "foregroundColor": {"red": 0.35, "green": 0.35, "blue": 0.45}}}},
            "fields": "userEnteredFormat(textFormat)"}})

        requests.append({"sortRange": {
            "range": {"sheetId": ws.id, "startRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 10},
            "sortSpecs": [{"dimensionIndex": 0, "sortOrder": "DESCENDING"}]}})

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


def main():
    csv_only = "--csv" in sys.argv
    jsearch_only = "--jsearch" in sys.argv
    usajobs_only = "--usajobs" in sys.argv
    careers_only = "--careers" in sys.argv
    reset_sheet = "--reset" in sys.argv
    run_all = not jsearch_only and not usajobs_only and not careers_only

    print(f"job-search-aggregator  {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")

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

    if run_all or careers_only:
        log("Searching The Muse...")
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

    seen = {}
    unique_jobs = []
    for job in all_jobs:
        if job["job_id"] not in seen:
            seen[job["job_id"]] = True
            unique_jobs.append(job)
    log(f"Found {len(unique_jobs)} unique (removed {len(all_jobs)-len(unique_jobs)} dupes)")

    if ALLOWED_LOCATIONS:
        before = len(unique_jobs)
        unique_jobs = [j for j in unique_jobs if location_matches(j.get("location", ""), ALLOWED_LOCATIONS)]
        dropped = before - len(unique_jobs)
        if dropped: log(f"Dropped {dropped} outside target areas")

    cutoff = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")
    before = len(unique_jobs)
    unique_jobs = [j for j in unique_jobs if (j.get("date_posted", "") >= cutoff or not j.get("date_posted", ""))]
    stale = before - len(unique_jobs)
    if stale: log(f"Dropped {stale} stale listings (older than 14 days)")

    existing_ids, _ = load_existing_ids()
    new_jobs = [j for j in unique_jobs if j["job_id"] not in existing_ids]
    log(f"After dedup: {len(new_jobs)} NEW (tracking {len(existing_ids)} existing)")

    if not new_jobs:
        log("No new listings."); return

    new_jobs.sort(key=lambda x: x["match_score"], reverse=True)
    scored = [j for j in new_jobs if j["match_score"] > 0]
    unscored = len(new_jobs) - len(scored)

    jobs_to_save = scored if scored else new_jobs
    saved = False
    if not csv_only:
        saved = save_to_sheets(jobs_to_save, force_reset=reset_sheet)
    if csv_only or not saved:
        save_to_csv(jobs_to_save)

    print(f"\n  {len(scored)} scored, {unscored} filtered\n")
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
