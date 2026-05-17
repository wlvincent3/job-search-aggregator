# Job Search Aggregator

A Python tool that pulls job listings from 6+ sources, scores them against a custom profile, deduplicates across platforms, and syncs results to Google Sheets.

## The Problem

Job searching means checking dozens of career sites manually. Listings overlap across platforms. Tracking what you've already seen is a spreadsheet nightmare.

## What This Does

- Pulls from **JSearch** (LinkedIn / Indeed / Glassdoor), **USAJobs**, **Greenhouse** boards, **Lever** boards, **The Muse**, and **Workday** career sites (S&P 500 companies)
- Scores each listing against a configurable profile (target roles, keywords, location)
- Applies negative filters to cut irrelevant listings automatically
- Deduplicates across all sources using content hashing
- Drops stale listings (>14 days old)
- Pushes new results to a Google Sheet with match scores and fit tags — or saves to CSV
- Runs from Terminal with a single command

## Setup

```bash
# 1. Clone this repo
git clone https://github.com/wlvincent3/job-search-aggregator.git
cd job-search-aggregator

# 2. Install dependencies
pip install gspread google-auth python-dotenv

# 3. Copy .env.example to .env and add your API keys
cp .env.example .env
```

Edit `.env` with your credentials:

| Key | Where to get it |
|-----|----------------|
| `RAPIDAPI_KEY` | [RapidAPI / JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) (free tier) |
| `USAJOBS_API_KEY` | [USAJobs Developer](https://developer.usajobs.gov/APIRequest/Index) (free) |
| `GOOGLE_SHEET_ID` | The ID from your Google Sheet's URL |
| `GOOGLE_CREDS_PATH` | Path to your [service account JSON](https://developers.google.com/sheets/api/quickstart/python) |

The tool works without any API keys — Greenhouse, Lever, Muse, and Workday sources are free with no authentication required.

## Usage

```bash
python3 job_scraper.py              # Full run (all sources)
python3 job_scraper.py --jsearch    # JSearch only
python3 job_scraper.py --usajobs    # USAJobs only
python3 job_scraper.py --careers    # Greenhouse + Lever + Muse + Workday only
python3 job_scraper.py --csv        # Save to CSV instead of Google Sheets
python3 job_scraper.py --reset      # Clear sheet and start fresh
```

## Customization

Edit the configuration section at the top of `job_scraper.py`:

- **`JSEARCH_QUERIES`** — search terms sent to LinkedIn/Indeed/Glassdoor
- **`USAJOBS_QUERIES`** — federal job keyword + location pairs
- **`GREENHOUSE_BOARDS` / `LEVER_BOARDS`** — specific companies to monitor
- **`SCORING_CATEGORIES`** — weighted keyword categories for match scoring
- **`NEGATIVE_TITLE_KEYWORDS`** — roles to filter out automatically
- **`ALLOWED_LOCATIONS`** — geographic filter list

## Built With

Python 3, standard library only (no external HTTP libraries needed). Optional: `gspread`, `google-auth` for Google Sheets sync. Built with AI assistance (Claude) as part of a broader project to apply AI tools to real workflow problems.
