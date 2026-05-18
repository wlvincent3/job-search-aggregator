# Job Search Aggregator

Pulls job listings from six sources, scores each against a configurable profile, deduplicates across platforms, and syncs results to Google Sheets or CSV.

## Sources

- **JSearch** (LinkedIn, Indeed, Glassdoor via RapidAPI)
- **USAJobs** (federal government)
- **Greenhouse** and **Lever** (company career boards)
- **The Muse** and **Workday** (no API key required)

## How It Works

1. Queries each source with configurable search terms and location filters
2. Scores listings by weighted keyword categories (configurable in `SCORING_CATEGORIES`)
3. Applies negative filters to drop irrelevant roles
4. Deduplicates via content hashing and drops stale listings (>14 days)
5. Writes new results to Google Sheets or CSV

## Setup

```bash
git clone https://github.com/wlvincent3/job-search-aggregator.git
cd job-search-aggregator
pip install gspread google-auth python-dotenv
cp .env.example .env
```

Add API keys to `.env`:

| Key | Source |
|-----|--------|
| `RAPIDAPI_KEY` | [RapidAPI / JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) (free tier) |
| `USAJOBS_API_KEY` | [USAJobs Developer](https://developer.usajobs.gov/APIRequest/Index) (free) |
| `GOOGLE_SHEET_ID` | Your Google Sheet URL |
| `GOOGLE_CREDS_PATH` | [Service account JSON](https://developers.google.com/sheets/api/quickstart/python) |

Greenhouse, Lever, Muse, and Workday require no keys.

## Usage

```bash
python3 job_scraper.py              # all sources
python3 job_scraper.py --jsearch    # JSearch only
python3 job_scraper.py --usajobs    # USAJobs only
python3 job_scraper.py --careers    # Greenhouse + Lever + Muse + Workday
python3 job_scraper.py --csv        # output to CSV instead of Sheets
python3 job_scraper.py --reset      # clear sheet before writing
```

## Configuration

Edit the top of `job_scraper.py`:

- `JSEARCH_QUERIES` — search terms for LinkedIn/Indeed/Glassdoor
- `USAJOBS_QUERIES` — keyword + location pairs for federal jobs
- `GREENHOUSE_BOARDS` / `LEVER_BOARDS` — companies to monitor
- `SCORING_CATEGORIES` — weighted keyword groups for match scoring
- `NEGATIVE_TITLE_KEYWORDS` — roles to exclude
- `ALLOWED_LOCATIONS` — geographic filter

## Stack

Python 3 (standard library). Optional: `gspread`, `google-auth` for Sheets sync.
