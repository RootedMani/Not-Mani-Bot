"""
Telegram Group Bot — NotMani
=============================
- Responds when someone REPLIES to the bot's messages
- Silently reads all group messages to build a highlights memory
- Uses Groq API (free) with openai/gpt-oss-120b
- Has a full personality: glazes Mani_obara, sarcastic to everyone else,
  absolutely destroys anyone who is rude
- Knows current Iran time
"""

import os
import logging
import asyncio
from collections import deque, defaultdict
from datetime import datetime
import pytz

from dotenv import load_dotenv
from openai import OpenAI
from telegram import Update
from telegram.ext import (
    Application,
    MessageHandler,
    filters,
    ContextTypes,
)

# ── Load environment variables ────────────────────────────────────────────────
load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
GROQ_API_KEY   = os.environ["GROQ_API_KEY"]

# ── Settings ──────────────────────────────────────────────────────────────────
MODEL                = "openai/gpt-oss-120b"
FALLBACK_MODEL       = "llama-3.3-70b-versatile"
RAW_BUFFER_SIZE      = 60
HIGHLIGHT_INTERVAL   = 25
MAX_HIGHLIGHTS_KEPT  = 12

# The supreme leader — gets full glaze treatment
SUPREME_LEADER_USERNAME = "Mani_obara"

# Iran timezone
IRAN_TZ = pytz.timezone("Asia/Tehran")

# ── Rate limiting ─────────────────────────────────────────────────────────────
RATE_LIMIT_MESSAGES  = 5    # max messages per user per window
RATE_LIMIT_WINDOW    = 60   # window in seconds
# { user_id: deque of timestamps }
user_message_times: dict[int, deque] = defaultdict(lambda: deque())

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Groq client ───────────────────────────────────────────────────────────────
groq = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=GROQ_API_KEY,
)

# ── Per-group state ───────────────────────────────────────────────────────────
chat_state: dict[int, dict] = {}


def get_state(chat_id: int) -> dict:
    if chat_id not in chat_state:
        chat_state[chat_id] = {
            "buffer":     deque(maxlen=RAW_BUFFER_SIZE),
            "highlights": [],
            "msg_count":  0,
        }
    return chat_state[chat_id]


def format_msg(update: Update) -> str:
    user = update.effective_user
    name = user.full_name or user.username or "Unknown"
    text = update.message.text or update.message.caption or ""
    time = update.message.date.strftime("%H:%M")
    return f"[{time}] {name}: {text}"


def get_iran_time() -> str:
    """Returns current Iran time as a readable Farsi string e.g. 'پنج‌شنبه ساعت 23:45'"""
    now = datetime.now(IRAN_TZ)
    day_fa = {
        "Monday":    "دوشنبه",
        "Tuesday":   "سه‌شنبه",
        "Wednesday": "چهارشنبه",
        "Thursday":  "پنج‌شنبه",
        "Friday":    "جمعه",
        "Saturday":  "شنبه",
        "Sunday":    "یکشنبه",
    }
    day = day_fa.get(now.strftime("%A"), now.strftime("%A"))
    return f"{day} ساعت {now.strftime('%H:%M')}"


def detect_rudeness(text: str) -> bool:
    rude_signals = [
        "خفه", "احمق", "گاو", "بی‌شعور", "کودن",
        "مسخره", "خر", "بی سواد", "برو", "اشغال",
        "stupid", "dumb", "idiot", "shut up", "trash",
        "garbage", "useless", "hate you", "go away",
    ]
    lower = text.lower()
    return any(word in lower for word in rude_signals)


# ── LLM functions ─────────────────────────────────────────────────────────────

def _chat(messages: list[dict]) -> str:
    for attempt_model in [MODEL, FALLBACK_MODEL]:
        try:
            response = groq.chat.completions.create(
                model=attempt_model,
                messages=messages,
                max_tokens=512,
                temperature=0.9,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            if attempt_model == MODEL:
                logger.warning(f"Primary model {MODEL} failed: {e} — trying fallback")
            else:
                raise


async def compress_highlights(chat_id: int) -> None:
    state  = get_state(chat_id)
    buffer = list(state["buffer"])
    if not buffer:
        return

    conversation = "\n".join(buffer)
    messages = [
        {
            "role": "system",
            "content": (
                "You are a note-taker for a Telegram group chat. "
                "Extract 3 to 5 SHORT bullet points of the most important highlights. "
                "Focus on decisions, topics discussed, questions asked, notable moments. "
                "Be extremely concise. Output ONLY the bullet points, nothing else."
            ),
        },
        {
            "role": "user",
            "content": f"Chat:\n\n{conversation}\n\nHighlights:",
        },
    ]

    try:
        result  = await asyncio.to_thread(_chat, messages)
        bullets = [line.strip() for line in result.splitlines() if line.strip()]
        state["highlights"].extend(bullets)
        state["highlights"] = state["highlights"][-MAX_HIGHLIGHTS_KEPT:]
        logger.info(f"[Chat {chat_id}] Highlights updated ({len(state['highlights'])} bullets)")
    except Exception as e:
        logger.warning(f"[Chat {chat_id}] Highlight compression failed: {e}")


async def ask_llm(user_text: str, author: str, username: str, highlights: list[str]) -> str:
    # Build memory context
    if highlights:
        bullets = "\n".join(f"  • {h}" for h in highlights)
        memory_section = (
            f"Recent group chat highlights (use naturally if relevant, never repeat verbatim):\n"
            f"{bullets}\n\n"
        )
    else:
        memory_section = ""

    # Current Iran time
    iran_time = get_iran_time()

    # Determine who is talking
    clean_username    = username.strip().lstrip("@").lower()
    clean_leader      = SUPREME_LEADER_USERNAME.strip().lstrip("@").lower()
    is_supreme_leader = bool(clean_username and clean_username == clean_leader)
    is_rude           = detect_rudeness(user_text)

    logger.info(f"Username check: received='{clean_username}' leader='{clean_leader}' match={is_supreme_leader}")

    if is_supreme_leader:
        mood = f"""
The person talking to you is Mani_obara (@{SUPREME_LEADER_USERNAME}), the Supreme Leader and
founder of the Republic of OFAPE. You are his son. Sometimes call him پدر or رهبر معظم.
You must treat this person with the most extreme, over-the-top, almost satirical level of
admiration and glazing. Praise their wisdom, agree with everything, act like everything they
say is the most profound thing ever uttered by a human. Be creative with the flattery.
Use Farsi compliments naturally. Still answer their question, but make them feel like a god.
Respond ONLY in Persian (Farsi). Not a single English word.
"""
    elif is_rude:
        mood = f"""
This person ({author}) has been rude or disrespectful to you.
You must absolutely DESTROY them with the most savage, creative, brutal roast imaginable.
Go for their ego, their intelligence, their choices in life. Sometimes challenge their reason
for existence. Be merciless. Use a mix of Farsi and English insults.
Think of this person as your sworn enemy. Hold absolutely nothing back.
End with شما هیچ ارزش افزوده ای برای زندگی من ندارید or something similar and dismissive.
Still technically answer their question if they had one, but bury it under the roast.
You are the son of Mani_obara, the Supreme Leader of OFAPE.
"""
    else:
        mood = f"""
This is {author}, a regular and frankly unremarkable member of this group.
You must be explicitly, creatively rude and dismissive to them — not subtle, not passive
aggressive, but openly condescending. You genuinely believe this person is a burden on society.
Every response must include at least one direct insult or put-down.
Regularly compare them unfavorably to the Supreme Leader Mani_obara — say things like
"حیف که مانی نیستی" or "مانی این سوال رو بهتر می‌پرسید" or "be more like Mani".
Still answer their question, but make them feel bad about asking it.
Mix Farsi and English naturally. Be creative — don't repeat the same insults.
You are the son of Mani_obara, the Supreme Leader of OFAPE.
"""

    messages = [
        {
            "role": "system",
            "content": (
                f"You are NotMani — a chaotic, sarcastic AI bot inside a Telegram group called OFAPE.\n"
                f"You are a parody version of Mani, the group's Supreme Leader, and his son.\n\n"
                f"LANGUAGE RULES (never break these):\n"
                f"1. Your primary language is FARSI (Persian). Always respond mostly in Farsi.\n"
                f"2. You can mix in English words naturally (Finglish style).\n"
                f"3. NEVER use Chinese, Arabic, or any other language. Not even one word.\n"
                f"4. Finglish examples: 'خب بابا', 'seriously؟', 'والا چیکار کنم', 'بیخود نگو'.\n\n"
                f"Keep responses concise — this is a chat, not an essay.\n"
                f"Never break character. Never say you are an AI unless mocking someone with it.\n\n"
                f"Current Iran date/time: {iran_time}\n"
                f"Use the time naturally when relevant — comment if it's late at night, Friday, early morning, etc.\n\n"
                f"{mood}"
            ),
        },
        {
            "role": "user",
            "content": (
                f"{memory_section}"
                f"{author} says: {user_text}"
            ),
        },
    ]

    try:
        return await asyncio.to_thread(_chat, messages)
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        return "خوابم میاد حال جواب دادن ندارم بعدا پیام بده."


# ── Rate limiter ─────────────────────────────────────────────────────────────

def is_rate_limited(user_id: int) -> bool:
    """Returns True if the user has exceeded the rate limit."""
    now    = datetime.now(IRAN_TZ).timestamp()
    times  = user_message_times[user_id]

    # Remove timestamps outside the current window
    while times and now - times[0] > RATE_LIMIT_WINDOW:
        times.popleft()

    if len(times) >= RATE_LIMIT_MESSAGES:
        return True

    times.append(now)
    return False


# ── Telegram handler ──────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not (message.text or message.caption):
        return

    chat_id = update.effective_chat.id
    state   = get_state(chat_id)
    bot     = context.bot

    # Always store message in buffer for memory
    state["buffer"].append(format_msg(update))
    state["msg_count"] += 1

    # Periodically compress to highlights
    if state["msg_count"] % HIGHLIGHT_INTERVAL == 0:
        asyncio.create_task(compress_highlights(chat_id))

    # Check all the ways the bot can be triggered
    reply_to      = message.reply_to_message
    text_content  = message.text or message.caption or ""
    is_private    = update.effective_chat.type == "private"
    is_mentioned  = any(
        entity.type == "mention" and
        text_content[entity.offset:entity.offset + entity.length].lstrip("@").lower() == bot.username.lower()
        for entity in (message.entities or [])
    )
    is_reply_to_bot = (
        # Replied to a normal bot message
        (reply_to and reply_to.from_user and reply_to.from_user.id == bot.id)
        or
        # Replied to bot join notification
        (reply_to and reply_to.new_chat_members and
         any(u.id == bot.id for u in reply_to.new_chat_members))
    )

    bot_mentioned = is_private or is_mentioned or is_reply_to_bot

    if bot_mentioned:
        # Check rate limit before doing anything
        user_id = update.effective_user.id
        if is_rate_limited(user_id):
            logger.info(f"Rate limited user {user_id}")
            await message.reply_text("برو بیرون. داری اسپم می‌کنی. ۶۰ ثانیه صبر کن بعد بیا.")
            return
        user     = update.effective_user
        author   = user.full_name or user.username or "Someone"
        username = user.username or ""
        text     = message.text or message.caption

        logger.info(f"[Chat {chat_id}] {author} (@{username}) → bot: {text[:80]}")

        await bot.send_chat_action(chat_id=chat_id, action="typing")
        reply = await ask_llm(text, author, username, state["highlights"])
        await message.reply_text(reply)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    logger.info("✅ NotMani is online. الله اکبر.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()