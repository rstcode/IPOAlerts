import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html import unescape


def normalize_gmp_payload(payload):
    if isinstance(payload, dict):
        if isinstance(payload.get("ipoList"), list):
            return payload["ipoList"]

        normalized = []
        section = payload.get("MB")
        if isinstance(section, list):
            for item in section:
                if not isinstance(item, dict):
                    continue

                date_text = item.get("date") or ""
                open_dt, end_dt = _parse_date_range(date_text)
                gmp_amount = _parse_amount(str(item.get("num") or item.get("gmp") or ""))
                gmp_percent = _parse_amount(str(item.get("pct") or item.get("gmpPercent") or ""))
                if not gmp_percent and item.get("gmpText"):
                    gmp_text = str(item.get("gmpText", ""))
                    parts = re.findall(r"[-+]?\d+(?:\.\d+)?", gmp_text)
                    if len(parts) >= 2:
                        gmp_amount = _parse_amount(parts[0])
                        gmp_percent = _parse_amount(parts[1])

                normalized.append({
                    "company_short_name": item.get("name") or "",
                    "issue_open_dt": open_dt or f"{datetime.now(timezone.utc).date().isoformat()}T00:00:00.000Z",
                    "issue_end_dt": end_dt or f"{datetime.now(timezone.utc).date().isoformat()}T00:00:00.000Z",
                    "ipo_status": _infer_ipo_status(open_dt or "", end_dt or ""),
                    "gmp": gmp_amount,
                    "gmp_percent_calc": gmp_percent or "0",
                    "ipo_price": "",
                    "url": item.get("url") or item.get("link") or item.get("ipo_url") or "",
                })
        return normalized

    if isinstance(payload, list):
        return payload

    return []


def _extract_text(html: str) -> str:
    text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.S | re.I)
    text = re.sub(r'<[^>]+>', '', text)
    return unescape(text).strip()


def _parse_amount(text: str) -> str:
    if not text:
        return ""
    text = unescape(text)
    text = text.replace("₹", "").replace("Rs", "").replace("INR", "").replace("%", "")
    text = text.strip().replace("\xa0", " ")
    text = re.sub(r'[\s,]+', '', text)
    return "" if text in ("-", "–", "—", "") else text


def _parse_day_month(value: str, reference: date, fallback_month: int | None = None) -> date | None:
    value = value.strip()
    match = re.match(r'^(\d{1,2})(?:\s+([A-Za-z]{3}))?$', value)
    if not match:
        return None
    day = int(match.group(1))
    month_str = match.group(2)

    if month_str:
        try:
            month = datetime.strptime(month_str.title(), "%b").month
        except ValueError:
            return None
    elif fallback_month is not None:
        month = fallback_month
    else:
        month = reference.month

    year = reference.year
    if month < reference.month - 6:
        year += 1
    elif month > reference.month + 6:
        year -= 1

    try:
        return date(year, month, day)
    except ValueError:
        return None


def _parse_date_range(text: str) -> tuple[str, str] | tuple[None, None]:
    if not text:
        return None, None

    cleaned = re.sub(r'[\(\)]', '', text)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    parts = [part.strip() for part in re.split(r'\s*-\s*', cleaned) if part.strip()]
    if len(parts) != 2:
        return None, None

    today = datetime.now(timezone.utc).date()
    start_part, end_part = parts[0], parts[1]

    start_month = None
    end_month = None

    start_month_match = re.search(r'([A-Za-z]{3})', start_part)
    if start_month_match:
        try:
            start_month = datetime.strptime(start_month_match.group(1).title(), "%b").month
        except ValueError:
            start_month = None

    end_month_match = re.search(r'([A-Za-z]{3})', end_part)
    if end_month_match:
        try:
            end_month = datetime.strptime(end_month_match.group(1).title(), "%b").month
        except ValueError:
            end_month = None

    start = _parse_day_month(start_part, today, fallback_month=end_month if start_month is None else None)
    end = _parse_day_month(end_part, today, fallback_month=start_month if end_month is None else None)
    if not start or not end:
        return None, None

    if end < start:
        end = date(start.year + 1, end.month, end.day)

    return start.isoformat() + "T00:00:00.000Z", end.isoformat() + "T00:00:00.000Z"


def _infer_ipo_status(open_date: str, close_date: str) -> str:
    try:
        start = datetime.fromisoformat(open_date[:10]).date()
        end = datetime.fromisoformat(close_date[:10]).date()
    except Exception:
        return "Upcoming"

    today = datetime.now(timezone.utc).date()
    if start <= today <= end:
        return "Open"
    if end < today:
        return "Closed"
    return "Upcoming"


def _is_mainboard_ipo(company_html: str) -> bool:
    spans = re.findall(r'<span[^>]*>(.*?)</span>', company_html, flags=re.S | re.I)
    for span in spans:
        if _extract_text(span).strip().lower() == "mainboard":
            return True
    return False


def parse_gmp_html_to_json(html: str) -> list:
    rows = re.findall(r'<tr[^>]*\bid="ipo-[^"]*"[^>]*>(.*?)</tr>', html, flags=re.S | re.I)
    parsed = []

    for row in rows:
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, flags=re.S | re.I)
        if len(cells) < 5:
            continue

        company_html = cells[0]
        if not _is_mainboard_ipo(company_html):
            continue

        issue_price_html = cells[1]
        gmp_html = cells[2]
        gmp_pct_html = cells[3]

        company_name_match = re.search(r'<a[^>]*>(.*?)</a>', company_html, flags=re.S | re.I)
        company = _extract_text(company_name_match.group(1)) if company_name_match else _extract_text(company_html)

        company_url_match = re.search(r'<a[^>]*href=["\']([^"\']+)["\'][^>]*>', company_html, flags=re.S | re.I)
        company_url = company_url_match.group(1) if company_url_match else ""

        date_match = re.search(r'([0-9]{1,2}\s+[A-Za-z]{3}\s*-\s*[0-9]{1,2}\s+[A-Za-z]{3})', company_html)
        open_dt, end_dt = _parse_date_range(date_match.group(1)) if date_match else (None, None)

        issue_price = _parse_amount(_extract_text(issue_price_html))
        gmp_amount = _parse_amount(_extract_text(gmp_html))
        gmp_percent = _extract_text(gmp_pct_html).replace("%", "").strip()
        if gmp_percent in ("", "--"):
            gmp_percent = "0"

        parsed.append({
            "company_short_name": company,
            "issue_open_dt": open_dt or f"{datetime.now(timezone.utc).date().isoformat()}T00:00:00.000Z",
            "issue_end_dt": end_dt or f"{datetime.now(timezone.utc).date().isoformat()}T00:00:00.000Z",
            "ipo_status": _infer_ipo_status(open_dt or "", end_dt or ""),
            "gmp": gmp_amount,
            "gmp_percent_calc": gmp_percent,
            "ipo_price": issue_price,
            "url": company_url,
        })

    return parsed


def normalize_ipo_name(name: str) -> str:
    name = re.sub(r'\s+IPO$', '', name.strip(), flags=re.I)
    return re.sub(r'[^a-z0-9]', '', name.lower())


def parse_recent_listing_html(html: str, today: date | None = None) -> list[dict]:
    if today is None:
        ist = timezone(timedelta(hours=5, minutes=30))
        today = datetime.now(timezone.utc).astimezone(ist).date()
        #today = date(2026, 12, 10)  # Debug date: 10th December 2026

    yesterday = today - timedelta(days=1)
        
    section_match = re.search(
        r'<section\b(?=[^>]*\bid=["\']recent["\'])[^>]*>(.*?)</section>',
        html,
        flags=re.S | re.I,
    )
    if not section_match:
        raise ValueError("Could not find the recent listings section in IPO Guru HTML")

    table_match = re.search(r'<table\b[^>]*>(.*?)</table>', section_match.group(1), flags=re.S | re.I)
    if not table_match:
        raise ValueError("Could not find the recent listings table in IPO Guru HTML")

    rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', table_match.group(1), flags=re.S | re.I)
    listings = []
    for row in rows:
        cells = {}
        for attributes, content in re.findall(r'<td\b([^>]*)>(.*?)</td>', row, flags=re.S | re.I):
            label_match = re.search(r'\bdata-label=["\']([^"\']+)["\']', attributes, flags=re.I)
            if label_match:
                cells[label_match.group(1)] = content

        required_fields = {"IPO", "Listed on", "Issue price", "Listing price"}
        if not required_fields.issubset(cells):
            continue

        company_match = re.search(r'<a\b[^>]*>(.*?)</a>', cells["IPO"], flags=re.S | re.I)
        if not company_match:
            raise ValueError("Recent listing row is missing its IPO name")

        company = _extract_text(company_match.group(1))
        url_match = re.search(r'\bhref=["\']([^"\']+)["\']', cells["IPO"], flags=re.I)
        date_match = re.search(
            r'<time\b[^>]*\bdatetime=["\'](\d{4}-\d{2}-\d{2})["\']',
            cells["Listed on"],
            flags=re.I,
        )
        if not date_match:
            raise ValueError(f"Recent listing row is missing its listing date: {company}")
        listed_on = date_match.group(1)
        if listed_on != yesterday.isoformat():
            continue

        issue_price = _parse_amount(_extract_text(cells["Issue price"]))
        listing_price = _parse_amount(_extract_text(cells["Listing price"]))
        try:
            issue_amount = Decimal(issue_price)
            listing_amount = Decimal(listing_price)
            if issue_amount <= 0:
                raise InvalidOperation
        except InvalidOperation as exc:
            raise ValueError(f"Recent listing row has invalid prices: {company}") from exc

        listing_percentage = (
            (listing_amount - issue_amount) / issue_amount * Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        listings.append({
            "company_short_name": re.sub(r'\s+IPO$', '', company, flags=re.I),
            "listed_on": listed_on,
            "ipo_price": issue_price,
            "listing_price": listing_price,
            "listing_percentage": float(listing_percentage),
            "url": unescape(url_match.group(1)) if url_match else "",
        })

    return listings
