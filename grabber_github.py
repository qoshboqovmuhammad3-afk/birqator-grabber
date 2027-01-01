import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
BUFFER_CHANNEL = os.environ["BUFFER_CHANNEL_ID"].strip()
TARGET_CHANNEL = os.environ.get("TARGET_CHANNEL", "@birqator_uz").strip()

RSS_FEEDS = [
    ("Kun.uz", "https://kun.uz/news/rss"),
    ("Daryo.uz", "https://daryo.uz/feed/"),
    ("Gazeta.uz", "https://www.gazeta.uz/oz/rss/"),
    ("Spot.uz", "https://www.spot.uz/rss/"),
]

CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/"
STATE_FILE = Path("state.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; BirQatorBot/1.0)"}


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"seen": [], "last_cbu_date": ""}


def save_state(state: dict) -> None:
    state["seen"] = state.get("seen", [])[-300:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def clean_text(raw: str, limit: int = 240) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "..."
    return text


def send_telegram(text: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": BUFFER_CHANNEL,
            "text": text,
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        resp.read()


def process_cbu(state: dict) -> None:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if state.get("last_cbu_date") == today:
        return
    try:
        data = json.loads(fetch_bytes(CBU_URL).decode("utf-8"))
        wanted = {"USD": "🇺🇸 1 USD", "EUR": "🇪🇺 1 EUR", "RUB": "🇷🇺 1 RUB"}
        lines = []
        date_str = ""
        for item in data:
            ccy = item.get("Ccy")
            if ccy in wanted:
                diff = item.get("Diff", "0")
                arrow = "📈" if not str(diff).startswith("-") else "📉"
                lines.append(f"{wanted[ccy]} = {item.get('Rate')} so‘m ({arrow} {diff})")
                date_str = item.get("Date", "")
        if lines:
            msg = (
                f"Markaziy bank rasmiy valyuta kurslari ({date_str}):\n\n"
                + "\n".join(lines)
                + f"\n\n👉 {TARGET_CHANNEL}"
            )
            send_telegram(msg)
            state["last_cbu_date"] = today
            print("Valyuta kursi yuborildi!")
            time.sleep(1.5)
    except Exception as exc:
        print("CBU xatosi:", exc)


def process_rss(state: dict) -> None:
    seen = set(state.get("seen", []))
    is_first_run = len(seen) == 0

    for source_name, feed_url in RSS_FEEDS:
        try:
            root = ET.fromstring(fetch_bytes(feed_url))
            items = root.findall(".//item")
            limit = 1 if is_first_run else 3
            new_items = []
            for item in items[:10]:
                link = (item.findtext("link") or "").strip()
                title = clean_text(item.findtext("title") or "", 160)
                desc = clean_text(item.findtext("description") or "", 220)
                uid = link or title
                if not uid or uid in seen:
                    continue
                new_items.append((uid, title, desc))
                if len(new_items) >= limit:
                    break

            for uid, title, desc in reversed(new_items):
                body = f"{title}\n\n{desc}" if desc and desc != title else title
                msg = f"{body}\n\nManba: {source_name}\n👉 {TARGET_CHANNEL}"
                send_telegram(msg)
                state.setdefault("seen", []).append(uid)
                seen.add(uid)
                print(f"Yuborildi ({source_name}): {title}")
                time.sleep(1.5)
        except Exception as exc:
            print(f"RSS xatosi ({source_name}):", exc)


def main():
    state = load_state()
    process_cbu(state)
    process_rss(state)
    save_state(state)


if __name__ == "__main__":
    main()
