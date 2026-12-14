# IPO Alerts

Python tools for Indian IPO GMP alerts, listing-day updates, and application-status checks. The main alert stores GMP history in Firebase Realtime Database and sends updates through Telegram.

## Main alert

Run `main.py` to:

1. Fetch IPO GMP data from IPO Guru, or use `mockdata.json` when mock mode is enabled.
2. Select IPOs with GMP of at least 20% that are open or due to open within seven days.
3. Group qualifying IPOs into closing today, open now, and upcoming.
4. Save daily GMP observations under `gmp_history/{ipo_key}/{date}` in Firebase.
5. Read IPO Guru's mainboard listing table and select entries listed today (IST) that match IPOs already saved in Firebase.
6. Send the alert and any matching listing prices and calculated listing gains to Telegram.

Listing gain is calculated as:

```text
(listing price - issue price) / issue price * 100
```

The listing table is checked even when there are no qualifying open or upcoming IPOs, so a saved IPO listed today can still trigger a Telegram message.

## Requirements

- Python 3.10 or later
- Telegram bot token and chat ID
- Firebase Realtime Database URL and service-account JSON

Install dependencies from the repository root:

```powershell
py -m pip install -r requirements.txt
```

## Configuration

The application loads environment variables and supports a local `.env` file. In PowerShell, set the required values for the current session:

```powershell
$env:TELEGRAM_BOT_TOKEN = "your-bot-token"
$env:TELEGRAM_CHAT_ID = "your-chat-id"
$env:FIREBASE_DATABASE_URL = "https://your-project-default-rtdb.firebaseio.com"
$env:FIREBASE_SERVICE_ACCOUNT_JSON = Get-Content -Raw .\service-account.json
```

Keep tokens, service-account data, and other private values out of source control.

Optional GMP mock mode:

```powershell
$env:IS_MOCK = "true"
```

Mock mode uses `mockdata.json` for GMP input only. Firebase, Telegram, and the live listing page are still used by the main alert.

## Run and test

Run the main alert:

```powershell
py main.py
```

Run the KFintech application-status utility:

```powershell
$env:IPO_NAME_PREFIX = "IPO name prefix"
$env:PAN_COMMA = "PAN1,PAN2"
py fetch_ipo_status.py
```

`PAN_COMMA` can be omitted to enter PANs interactively. Treat PANs as sensitive and do not commit them or place them in shared logs.

Run the unit tests:

```powershell
py -m unittest discover -s tests -v
```

The GitHub Actions workflows can also be started manually from the Actions tab. Configure the repository secrets required by the workflow before running it.

## Project files

- `main.py` - GMP filtering, Firebase history updates, listing checks, and alert orchestration.
- `html_parser.py` - GMP payload and IPO Guru listing HTML parsing.
- `ipo_firebase_data.py` - Firebase initialization and GMP-history access.
- `telegram_alert.py` - Telegram message formatting and sending, including application-status results.
- `fetch_ipo_status.py` - KFintech IPO application-status lookup.
- `emaillib.py` - HTML IPO email helpers.
- `testgenai.py` - Standalone Gemini API example; requires `GEMINI_API_KEY`.
- `mockdata.json` - Sample GMP payload for mock mode.
- `tests/` - Unit tests for parsing, filtering, and Telegram formatting.
