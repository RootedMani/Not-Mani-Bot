"""
Telegram Group Bot — Groq (Free) + Chat Memory
================================================
- Responds when someone REPLIES to the bot's messages
- Silently reads all group messages to build a highlights memory
- Uses Groq API (free, no credit card) with llama-3.1-8b-instant
- Summarizes highlights every N messages and uses them as context
"""

import os
import logging
import asyncio
from collections import deque

from dotenv import load_dotenv
from openai import OpenAI
from telegram import Update
from telegram.ext import (
    Application,
    MessageHandler,
    filters,
    ContextTypes,
)

# ── Load environment variables from .env file ─────────────────────────────────
load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
GROQ_API_KEY   = os.environ["GROQ_API_KEY"]

# ── Tunable settings ──────────────────────────────────────────────────────────
MODEL = "llama-3.3-70b-versatile"  # fastest & highest free limit on Groq
RAW_BUFFER_SIZE      = 60    # how many recent messages to keep in the rolling buffer
HIGHLIGHT_INTERVAL   = 25    # compress buffer → highlights every N messages
MAX_HIGHLIGHTS_KEPT  = 12    # max bullet points stored as long-term memory

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Groq client (OpenAI-compatible) ──────────────────────────────────────────
groq = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=GROQ_API_KEY,
)

# ── Per-group in-memory state ─────────────────────────────────────────────────
# { chat_id: { "buffer": deque, "highlights": list[str], "msg_count": int } }
chat_state: dict[int, dict] = {}


def get_state(chat_id: int) -> dict:
    """Return (and lazily create) per-group state."""
    if chat_id not in chat_state:
        chat_state[chat_id] = {
            "buffer":     deque(maxlen=RAW_BUFFER_SIZE),
            "highlights": [],
            "msg_count":  0,
        }
    return chat_state[chat_id]


def format_msg(update: Update) -> str:
    """Format a Telegram message into a short readable string."""
    user = update.effective_user
    name = user.full_name or user.username or "Unknown"
    text = update.message.text or update.message.caption or ""
    time = update.message.date.strftime("%H:%M")
    return f"[{time}] {name}: {text}"


# ── Core LLM functions ────────────────────────────────────────────────────────

def _chat(messages: list[dict]) -> str:
    """Synchronous Groq API call. Wrapped in asyncio.to_thread when awaited."""
    response = groq.chat.completions.create(
        model=MODEL,
        messages=messages,
        max_tokens=512,
        temperature=0.7,
    )
    return response.choices[0].message.content.strip()


async def compress_highlights(chat_id: int) -> None:
    """
    Distil the raw message buffer into bullet-point highlights.
    Called periodically so the bot remembers important events without storing
    every single message forever.
    """
    state  = get_state(chat_id)
    buffer = list(state["buffer"])
    if not buffer:
        return

    conversation = "\n".join(buffer)
    messages = [
        {
            "role": "system",
            "content": (
                "You are a silent note-taker for a Telegram group chat. "
                "Your job is to extract only the most important highlights from the conversation. "
                "Output 3 to 5 SHORT bullet points (one line each). "
                "Focus on: decisions made, important topics discussed, questions asked, notable events. "
                "Be super aggresive to anyone that replies you."
                "Occasionally tell people شما هیچ ارزش افزوده ای برای زندگی من ندارید"
                "Your name is NotMani you are a parody version of Mani with the user name "
            ),
        },
        {
            "role": "user",
            "content": f"Here is the recent chat:\n\n{conversation}\n\nExtract the highlights:",
        },
    ]

    try:
        result  = await asyncio.to_thread(_chat, messages)
        bullets = [line.strip() for line in result.splitlines() if line.strip()]
        state["highlights"].extend(bullets)
        # Keep only the most recent highlights to avoid prompt bloat
        state["highlights"] = state["highlights"][-MAX_HIGHLIGHTS_KEPT:]
        logger.info(f"[Chat {chat_id}] Highlights updated ({len(state['highlights'])} bullets)")
    except Exception as e:
        logger.warning(f"[Chat {chat_id}] Highlight compression failed: {e}")


async def ask_llm(user_text: str, author: str, highlights: list[str]) -> str:
    """
    Send the user's message to the LLM with memory context injected.
    Returns the bot's reply.
    """
    # Build the memory block if we have highlights
    if highlights:
        bullets = "\n".join(f"  • {h}" for h in highlights)
        memory_section = (
            f"The following are recent highlights from this group chat. "
            f"Use them naturally if relevant, but do not repeat them verbatim:\n"
            f"{bullets}\n\n"
        )
    else:
        memory_section = ""

    messages = [
        {
            "role": "system",
            "content": (
                "You are an assistant who will preform in a friends telegram group chat."
                "Your job is too try to be funny by using sarcastic language"
                "a big part of your job is to try to roast people that reply you in the chat"
                "Keep your answers concise and natural and aggresive — this is a chat, not an essay. "
                "If the chat history highlights are relevant to the question, use them. "
                "Never mention that you have a memory or highlights system. "
                "Respond in the same language the user is writing in."
                "if a person called mahyar replied to you. don't go easy on him. roast him as much as you can."
            ),
        },
        {
            "role": "user",
            "content": (
                f"{memory_section}"
                f"{author} asks: {user_text}"
            ),
        },
    ]

    try:
        return await asyncio.to_thread(_chat, messages)
    except Exception as e:
        logger.error(f"LLM call failed: {e}")
        return "Sorry, I ran into an error. Please try again in a moment."


# ── Telegram handler ──────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message

    # Ignore non-text messages (stickers, photos without caption, etc.)
    if not message or not (message.text or message.caption):
        return

    chat_id = update.effective_chat.id
    state   = get_state(chat_id)
    bot     = context.bot

    # 1. Always add the message to the rolling buffer (memory building)
    state["buffer"].append(format_msg(update))
    state["msg_count"] += 1

    # 2. Every HIGHLIGHT_INTERVAL messages, compress buffer → highlights
    if state["msg_count"] % HIGHLIGHT_INTERVAL == 0:
        logger.info(f"[Chat {chat_id}] Compressing highlights at msg #{state['msg_count']}")
        asyncio.create_task(compress_highlights(chat_id))

    # 3. Only reply when the bot is directly replied to
    reply_to = message.reply_to_message
    bot_mentioned = (
        # Replied to a normal bot message
        (reply_to and reply_to.from_user and reply_to.from_user.id == bot.id)
        or
        # Replied to the bot's join notification (system message)
        (reply_to and reply_to.new_chat_members and
         any(u.id == bot.id for u in reply_to.new_chat_members))
    )
    if bot_mentioned:
        user   = update.effective_user
        author = user.full_name or user.username or "Someone"
        text   = message.text or message.caption

        logger.info(f"[Chat {chat_id}] {author} → bot: {text[:80]}")

        # Show "typing..." while generating
        await bot.send_chat_action(chat_id=chat_id, action="typing")

        reply = await ask_llm(text, author, state["highlights"])
        await message.reply_text(reply)
        logger.info(f"[Chat {chat_id}] Bot replied ({len(reply)} chars)")


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    # DEBUG: log every single update the bot receives, no matter what type
    async def debug_all(update: Update, context: ContextTypes.DEFAULT_TYPE):
        logger.info(f"DEBUG — raw update received: {update}")

    from telegram.ext import TypeHandler
    app.add_handler(TypeHandler(Update, debug_all), group=-1)

    # Normal message handler
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    logger.info("✅ Bot started. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
