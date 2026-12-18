import os
import json
import requests
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from html_parser import (
    normalize_gmp_payload,
    normalize_ipo_name,
    parse_gmp_html_to_json,
    parse_recent_listing_html,
)
from telegram_alert import send_telegram_message, format_telegram_message
from ipo_firebase_data import (
    get_saved_ipo_keys,
    save_gmp_history,
    load_ipo_gmp_history,
)

load_dotenv()

GMP_UI_URL = 'https://www.ipoguru.in/live-ipo-gmp'
LISTING_UI_URL = 'https://www.ipoguru.in/mainboard-ipos'
GMP_THRESHOLD = 20.0

IS_MOCK = os.getenv("IS_MOCK", "false").lower() in ("1", "true", "yes")
REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.google.com/",
    "X-Requested-With": "XMLHttpRequest",
}


# ------------------ Helpers ------------------

def parse_date(date_str):
    return datetime.fromisoformat(date_str[:10]).date()


def save_gmp_history_data(ipo_list):
    for ipo in ipo_list:
        company = ipo.get("company_short_name", "").strip().replace(" ", "_")
        if not company:
            continue

        gmp_amount = ipo.get("gmp", "")
        gmp_percent = float(ipo.get("gmp_percent_calc", 0))
        observation_date = datetime.now(timezone.utc).date().isoformat()
        save_gmp_history(company, observation_date, gmp_amount, gmp_percent)
        # Add GMP history to the IPO object for the Telegram message.
        ipo["gmp_history"] = load_ipo_gmp_history(company)



def fetch_url(url: str, timeout: int = 20):
    last_error = None
    for attempt in range(2):
        try:
            response = requests.get(url, timeout=timeout, headers=REQUEST_HEADERS, allow_redirects=True)
            if response.status_code < 400:
                return response
            last_error = RuntimeError(f"{response.status_code} {response.reason}")
            if response.status_code in {403, 429} and attempt == 0:
                print(f"[WARN] Retrying {url} after HTTP {response.status_code}")
        except requests.RequestException as exc:
            last_error = exc
            if attempt == 0:
                print(f"[WARN] Request failed for {url}: {exc}")
    raise last_error or RuntimeError(f"Failed to fetch {url}")


def fetch_gmp_data():

    if IS_MOCK:
        mock_path = os.path.join(os.path.dirname(__file__), "mockdata.json")
        if not os.path.exists(mock_path):
            print("[ERROR] IS_MOCK is true but mockdata.json not found")
            return []
        try:
            with open(mock_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return normalize_gmp_payload(data)
        except Exception as e:
            print(f"[ERROR] Failed to read mockdata.json: {e}")
            return []
    html = fetch_gmp_from_ui_url()
    if html:
        return parse_gmp_html_to_json(html)
    return []


def fetch_gmp_from_ui_url():
    try:
        response = fetch_url(GMP_UI_URL, timeout=20)
        return response.text
    except Exception as e:
        print(f"[ERROR] Failed to fetch GMP data from UI URL: {e}")
        return ""


def filter_saved_ipo_listings(listings, saved_ipo_keys):
    saved_names = {normalize_ipo_name(name) for name in saved_ipo_keys}
    return [
        listing
        for listing in listings
        if normalize_ipo_name(listing["company_short_name"]) in saved_names
    ]


def fetch_saved_ipo_listings():
    saved_ipo_keys = get_saved_ipo_keys()
    if not saved_ipo_keys:
        return []

    response = fetch_url(LISTING_UI_URL, timeout=20)
    listings = parse_recent_listing_html(response.text)
    return filter_saved_ipo_listings(listings, saved_ipo_keys)


def gmp_above_threshold(ipo):
    try:
        return float(ipo.get("gmp_percent_calc", 0)) >= GMP_THRESHOLD
    except ValueError:
        return False


# ------------------ Alert eligibility ------------------

def should_alert(ipo):
    today = datetime.now(timezone.utc).date()
    status = ipo.get("ipo_status")
    if status not in {"Open", "Upcoming"}:
        return False

    open_date = datetime.fromisoformat(ipo["issue_open_dt"][:10]).date()

    if status == "Open":
        return True

    return open_date <= today + timedelta(days=7)



# ------------------ Categorisation ------------------

def categorise_ipos(ipos):
    today = datetime.now(timezone.utc).date()
    next_7_days = today + timedelta(days=7)

    categories = {
        "last_day": [],
        "open_now": [],
        "upcoming": []
    }

    for ipo in ipos:
        open_date = parse_date(ipo["issue_open_dt"])
        close_date = parse_date(ipo["issue_end_dt"])
        status = ipo["ipo_status"]

        if status == "Open":
            if close_date == today:
                categories["last_day"].append(ipo)
            elif close_date > today:
                categories["open_now"].append(ipo)

        elif status == "Upcoming" and open_date <= next_7_days:
            categories["upcoming"].append(ipo)

    return categories


def sort_by_priority(ipos):
    def score(ipo):
        return float(ipo.get("gmp_percent_calc", 0))

    return sorted(ipos, key=score, reverse=True)


# ------------------ MAIN ------------------

def main():
    print("[INFO] High GMP IPO Alert started")

    ipo_list = fetch_gmp_data()
    print(f"[INFO] Fetched {len(ipo_list)} IPOs from GMP API")

    eligible = []

    for ipo in ipo_list:
        if not gmp_above_threshold(ipo):
            continue
        if not should_alert(ipo):
            continue
        eligible.append(ipo)

    if not eligible:
        print("[INFO] No qualifying IPOs today.")
    else:
        save_gmp_history_data(eligible)

    categories = categorise_ipos(eligible)

    for key in categories:
        categories[key] = sort_by_priority(categories[key])

    try:
        listing_ipos = fetch_saved_ipo_listings()
        print(f"[INFO] Found {len(listing_ipos)} IPOs listed yesterday in saved history")
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print(f"[WARN] Failed to fetch yesterday's IPO listings: {exc}")
        listing_ipos = []
    categories["today_listings"] = listing_ipos

    if not eligible and not listing_ipos:
        return

    message = format_telegram_message(categories)

    if send_telegram_message(message):
        print("✅ Telegram alert sent")
    else:
        print("❌ Telegram send failed")


if __name__ == "__main__":
    main()
