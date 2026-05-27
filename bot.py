"""
Telegram Group Bot
==================
- Kill switch: set KILL_SWITCH=true in env to disable all responses
- Blacklist: add numeric Telegram user IDs to BLACKLISTED_USER_IDS
- Rate limit: max 4 messages per 60 seconds per user
"""

import os
import logging
import asyncio
from collections import deque, defaultdict
from datetime import datetime, timezone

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

# ── Kill Switch ───────────────────────────────────────────────────────────────
KILL_SWITCH = os.environ.get("KILL_SWITCH", "false").lower() == "true"

# ── Blacklist ─────────────────────────────────────────────────────────────────
# Add numeric Telegram user IDs here to block them completely
# Example: {123456789, 987654321}
BLACKLISTED_USER_IDS: set[int] = set()

# ── Settings ──────────────────────────────────────────────────────────────────
MODEL               = "llama-3.3-70b-versatile"
FALLBACK_MODEL      = "llama-3.1-8b-instant"
RAW_BUFFER_SIZE     = 60
HIGHLIGHT_INTERVAL  = 25
MAX_HIGHLIGHTS_KEPT = 12

# ── Rate Limiting ─────────────────────────────────────────────────────────────
RATE_LIMIT_MESSAGES = 4    # max messages per window
RATE_LIMIT_WINDOW   = 60   # window in seconds
MIN_GAP_SECONDS     = 3    # minimum seconds between two messages from same user
user_message_times: dict[int, deque] = defaultdict(lambda: deque())
user_last_message:  dict[int, float] = {}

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
            "buffer":    deque(maxlen=RAW_BUFFER_SIZE),
            "highlights": [],
            "msg_count": 0,
        }
    return chat_state[chat_id]


def format_msg(update: Update) -> str:
    user = update.effective_user
    name = user.full_name or user.username or "Unknown"
    text = update.message.text or update.message.caption or ""
    time = update.message.date.strftime("%H:%M")
    return f"[{time}] {name}: {text}"


def is_rate_limited(user_id: int) -> bool:
    """Returns True if the user is sending too fast — silently ignore them."""
    now = datetime.now(timezone.utc).timestamp()

    last = user_last_message.get(user_id, 0)
    if now - last < MIN_GAP_SECONDS:
        logger.info(f"User {user_id} sending too fast ({now - last:.1f}s gap) — ignored")
        return True
    user_last_message[user_id] = now

    times = user_message_times[user_id]
    while times and now - times[0] > RATE_LIMIT_WINDOW:
        times.popleft()
    if len(times) >= RATE_LIMIT_MESSAGES:
        logger.info(f"User {user_id} exceeded {RATE_LIMIT_MESSAGES} msgs/{RATE_LIMIT_WINDOW}s — ignored")
        return True
    times.append(now)
    return False


# ── LLM functions ─────────────────────────────────────────────────────────────

def _chat(messages: list[dict]) -> str:
    for attempt_model in [MODEL, FALLBACK_MODEL]:
        try:
            response = groq.chat.completions.create(
                model=attempt_model,
                messages=messages,
                max_tokens=2048,
                temperature=0.7,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            if attempt_model == MODEL:
                logger.warning(f"Primary model failed: {e} — trying fallback")
            else:
                raise


async def compress_highlights(chat_id: int) -> None:
    state = get_state(chat_id)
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
                "Be extremely concise. Output ONLY the bullet points, nothing else."
            ),
        },
        {"role": "user", "content": f"Chat:\n\n{conversation}\n\nHighlights:"},
    ]
    try:
        result = await asyncio.to_thread(_chat, messages)
        bullets = [l.strip() for l in result.splitlines() if l.strip()]
        state["highlights"].extend(bullets)
        state["highlights"] = state["highlights"][-MAX_HIGHLIGHTS_KEPT:]
        logger.info(f"[Chat {chat_id}] Highlights updated ({len(state['highlights'])} bullets)")
    except Exception as e:
        logger.warning(f"[Chat {chat_id}] Highlight compression failed: {e}")


async def ask_llm(user_text: str, author: str, highlights: list[str]) -> str:
    if highlights:
        bullets = "\n".join(f"  • {h}" for h in highlights)
        memory_section = f"Recent conversation highlights:\n{bullets}\n\n"
    else:
        memory_section = ""

    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful AI assistant in a Telegram group chat. "
                "Be concise and conversational — keep replies short, like a real chat message. "
                "Answer in the same language the user writes in."
            ),
        },
        {
            "role": "user",
            "content": f"{memory_section}{author} says: {user_text}",
        },
    ]

    try:
        return await asyncio.to_thread(_chat, messages)
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        return "Sorry, I'm having trouble responding right now. Please try again."


# ── Telegram handler ──────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not (message.text or message.caption):
        return

    user    = update.effective_user
    chat_id = update.effective_chat.id
    bot     = context.bot

    if KILL_SWITCH:
        logger.info("Kill switch active — ignoring all messages")
        return

    if user.id in BLACKLISTED_USER_IDS:
        logger.info(f"Blocked user {user.id} tried to interact")
        return

    state = get_state(chat_id)

    # Always store the message in the buffer
    state["buffer"].append(format_msg(update))
    state["msg_count"] += 1

    if state["msg_count"] % HIGHLIGHT_INTERVAL == 0:
        asyncio.create_task(compress_highlights(chat_id))

    # Check if the bot was triggered
    reply_to     = message.reply_to_message
    text_content = message.text or message.caption or ""
    is_private   = update.effective_chat.type == "private"
    is_mentioned = any(
        entity.type == "mention" and
        text_content[entity.offset:entity.offset + entity.length].lstrip("@").lower() == bot.username.lower()
        for entity in (message.entities or [])
    )
    is_reply_to_bot = (
        (reply_to and reply_to.from_user and reply_to.from_user.id == bot.id)
        or
        (reply_to and reply_to.new_chat_members and
         any(u.id == bot.id for u in reply_to.new_chat_members))
    )

    if not (is_private or is_mentioned or is_reply_to_bot):
        return

    if is_rate_limited(user.id):
        logger.info(f"Rate limited user {user.id} (@{user.username}) — silent ignore")
        return

    author = user.full_name or user.username or "Someone"
    text   = message.text or message.caption

    logger.info(f"[Chat {chat_id}] {author} (@{user.username}) id={user.id} → {text[:80]}")

    await bot.send_chat_action(chat_id=chat_id, action="typing")
    reply = await ask_llm(text, author, state["highlights"])
    await message.reply_text(reply)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if KILL_SWITCH:
        logger.warning("⚠️ KILL SWITCH IS ACTIVE — bot will not respond to any messages")

    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("✅ Bot is online.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()