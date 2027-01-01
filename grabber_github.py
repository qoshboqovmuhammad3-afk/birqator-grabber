import asyncio
import json
import os
import re
from pathlib import Path
from telethon import TelegramClient
from telethon.sessions import StringSession

API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
STRING_SESSION = os.environ["TELEGRAM_STRING_SESSION"]
BUFFER_CHANNEL = int(os.environ["BUFFER_CHANNEL_ID"])
TARGET_CHANNEL = os.environ.get("TARGET_CHANNEL", "@birqator_uz")

DONOR_CHANNELS = [
    "@kunuzofficial",
    "@gazetauz_ozbek",
    "@daryo",
    "@centralbankuzbekistan",
    "@uzgidromet",
    "@huquqiyaxborot",
]
STOP_WORDS = ["stavka", "casino", "kazino", "reklama", "obuna bo‘ling", "bonus", "kredit"]
SIGNATURE_TEXT = f"Bir Qator — {TARGET_CHANNEL}"

MAX_VIDEO_SECONDS = 60
MIN_VIEWS = 300
MIN_REACTIONS = 5
STATE_FILE = Path("state.json")


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def count_reactions(message) -> int:
    if not message.reactions or not message.reactions.results:
        return 0
    return sum(r.count for r in message.reactions.results)


def passes_rules(message) -> tuple[bool, str]:
    text = (message.raw_text or "").strip()
    lower = text.lower()

    if not text and not message.photo and not message.video:
        return False, "Bo'sh post"
    if message.video and message.file and message.file.duration:
        if message.file.duration > MAX_VIDEO_SECONDS:
            return False, f"Video uzun ({message.file.duration}s)"
    if (message.views or 0) < MIN_VIEWS:
        return False, "Hali ko'rishlar kam"
    if count_reactions(message) < MIN_REACTIONS:
        return False, "Hali reaksiyalar kam"
    if re.search(r"(https?://|t\.me/)", lower):
        return False, "Havola bor"
    if "@" in lower:
        return False, "Begona @username bor"
    for word in STOP_WORDS:
        if word.lower() in lower:
            return False, f"Stop-so'z: {word}"
    return True, "OK"


async def main():
    state = load_state()
    async with TelegramClient(StringSession(STRING_SESSION), API_ID, API_HASH) as client:
        for channel in DONOR_CHANNELS:
            last_id = int(state.get(channel, 0))
            newest_id = last_id

            # Birinchi marta ishga tushganda faqat oxirgi 2 ta postni tekshiradi
            limit = 10 if last_id > 0 else 2
            msgs = []
            async for msg in client.iter_messages(channel, limit=limit, min_id=last_id):
                msgs.append(msg)

            # Eskisidan yangisiga tartib bilan yuboramiz
            for msg in reversed(msgs):
                if msg.id > newest_id:
                    newest_id = msg.id

                ok, reason = passes_rules(msg)
                if not ok:
                    print(f"O'tkazildi ({channel} #{msg.id}): {reason}")
                    continue

                clean = (msg.raw_text or "").strip()
                caption = f"{clean}\n\n👉 {SIGNATURE_TEXT}" if clean else SIGNATURE_TEXT
                media = msg.photo or msg.video or None

                await client.send_message(BUFFER_CHANNEL, caption, file=media)
                print(f"Buferga yuborildi: {channel} #{msg.id}")
                await asyncio.sleep(2)

            state[channel] = newest_id

    save_state(state)


if __name__ == "__main__":
    asyncio.run(main())
