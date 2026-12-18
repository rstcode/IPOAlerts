import os
import re
import requests
from datetime import datetime, timedelta, timezone
from html import escape

# ------------------ Telegram Sender ------------------

def send_telegram_message(message: str) -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        print("[ERROR] Telegram credentials missing")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }

    response = requests.post(url, json=payload, timeout=10)
    return response.status_code == 200


# ------------------ Formatting ------------------

def get_gmp_badge(gmp_percent: float):
    if gmp_percent >= 50:
        return "🔥"
    elif gmp_percent >= 30:
        return "⚡"
    else:
        return "✅"


def format_short_date(date_str: str) -> str:
    """Convert ISO date like '2026-01-13' or full datetime to '13 Jan'."""
    if not date_str:
        return "N/A"
    try:
        # Accept 'YYYY-MM-DD' or 'YYYY-MM-DDTHH:MM:SS' etc.
        date_part = date_str.split("T")[0]
        d = datetime.fromisoformat(date_part)
        return d.strftime("%d %b")
    except Exception:
        # Fallback: try to slice YYYY-MM-DD
        try:
            return date_str[:10].replace("-", " ")
        except Exception:
            return date_str


def format_telegram_message(categories, history=None):
    ist = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(timezone.utc).astimezone(ist).strftime("%d %b %Y")
    msg = f"🚀 <b>IPO Alert</b> · {today}\n\n"

    def render(title, ipos):
        nonlocal msg
        if not ipos:
            return

        msg += f"{title}\n"
        for index, ipo in enumerate(ipos, 1):
            name = escape(str(ipo["company_short_name"]))
            gmp = float(ipo.get("gmp_percent_calc", 0))
            link = ipo.get("url") or ipo.get("link") or ipo.get("ipo_url")
            link_text = f'<a href="{escape(str(link), quote=True)}">info</a>' if link else ""
            msg += (
                f"<b>{index}. {name} ({link_text})</b>\n"
                f" Date {format_short_date(ipo.get('issue_open_dt'))} – {format_short_date(ipo.get('issue_end_dt'))}\n"
                f" GMP ₹{escape(str(ipo.get('gmp', 'N/A')))} · <b>{gmp:.1f}%</b>\n"
            )

            previous = (history or {}).get(ipo["company_short_name"], {}).get("last_gmp_percent")
            if previous is not None:
                previous = float(previous)
                msg += f"📊 Yesterday → Today GMP: {previous:.1f}% → {gmp:.1f}% ({gmp - previous:+.1f}%)\n"
            else:
                history_values = [float(value) for value in ipo.get("gmp_history", []) if value is not None]
                if history_values:
                    trend = " → ".join(f"{value:.1f}%" for value in reversed(history_values[:3]))
                    msg += f" GMP trend: {trend}\n\n"


    render("🔴 <b>Closing today</b>", categories.get("last_day", []))
    render("🟢 <b>Open now</b>", categories.get("open_now", []))
    render("🟡 <b>Upcoming · next 7 days</b>", categories.get("upcoming", []))

    listed_ipos = categories.get("today_listings", [])
    if listed_ipos:
        msg += f"<b>Listed yesterday ({len(listed_ipos)}):</b>\n"
        for index, ipo in enumerate(listed_ipos, 1):
            name = escape(str(ipo["company_short_name"]))
            listing_percentage = float(ipo["listing_percentage"])
            issue_price = escape(str(ipo.get("ipo_price", "N/A")))
            listing_price = escape(str(ipo.get("listing_price", "N/A")))
            link = ipo.get("url")
            link_text = f' <a href="{escape(str(link), quote=True)}">info</a>' if link else ""
            msg += (
                f"<b>{name}</b>{link_text} \n"
                f"₹{issue_price} → ₹{listing_price} · (<b>{listing_percentage:+.2f}%</b>)\n\n"
            )

    return msg + "⚠️ <i>Verify before investing. -rstcode</i>"


def format_applicant_results_message(results, ipo_name: str) -> str:
    """Format applicant allotment results into a Telegram-friendly message."""
    total = len(results)
    successful = sum(1 for r in results if r.get("Status") == "Success")
    failed = total - successful

    msg = f"📣 <b>IPO allotment status</b>📣\n{ipo_name}.\n"
    msg += f"Total PAN's: {total} | Success: {successful} | Failed: {failed}\n\n"

    for r in results:
        pan = r.get("PAN")
        status = r.get("Status")
        if status == "Success":
            name = r.get("Name") or "N/A"
            name = re.sub(r'^(MR|MS)\.?\s+', '', name, flags=re.IGNORECASE)
            shares = r.get("All_Shares") if r.get("All_Shares") is not None else r.get("App_Shares", "0")
            msg += f"• {name}: <b>{shares} shares.</b>\n"

    msg += "\n<i>This is an allotment status triggerd by rstcode.</i>\n"
    return msg


def send_applicant_results(results, ipo_name: str) -> bool:
    """Format and send applicant results to Telegram using `send_telegram_message`.

    Returns True if the Telegram API reported success.
    """
    message = format_applicant_results_message(results, ipo_name)
    return send_telegram_message(message)
