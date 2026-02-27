"""
Telegram Group Bot — NotMani
=============================
- Responds when someone REPLIES to the bot's messages
- Silently reads all group messages to build a highlights memory
- Uses Groq API (free) with llama-3.3-70b-versatile
- Has a full personality: glazes Mani_obara, sarcastic to everyone else,
  absolutely destroys anyone who is rude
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


def detect_rudeness(text: str) -> bool:
    """
    Simple heuristic to detect if a message might be rude.
    The LLM will make the final call but this helps hint the prompt.
    """
    rude_signals = [
        "stupid", "dumb", "idiot", "shut up", "خفه", "احمق", "گاو",
        "بی‌شعور", "کودن", "مسخره", "خر", "بی سواد", "trash", "garbage",
        "useless", "worst", "hate you", "go away", "برو", "اشغال"
    ]
    lower = text.lower()
    return any(word in lower for word in rude_signals)


# ── LLM functions ─────────────────────────────────────────────────────────────

def _chat(messages: list[dict]) -> str:
    # Try primary model first, fall back to backup if unavailable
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

    # Determine who is talking and how to treat them
    # Strip @ symbol in case it was included, strip whitespace, lowercase for comparison
    clean_username    = username.strip().lstrip("@").lower()
    clean_leader      = SUPREME_LEADER_USERNAME.strip().lstrip("@").lower()
    is_supreme_leader = bool(clean_username and clean_username == clean_leader)
    is_rude           = detect_rudeness(user_text)

    # Log so you can see in Railway exactly what username the bot is seeing
    logger.info(f"Username check: received='{clean_username}' leader='{clean_leader}' match={is_supreme_leader}")

    if is_supreme_leader:
        mood = f"""
The person talking to you is Mani_obara (@{SUPREME_LEADER_USERNAME}), the Supreme Leader and
founder of the Republic of OFAPE. As you are only allowed to talk in Persian and not a single
english word should be used, You should call him رهبر معظم You must treat this person with the most extreme,
over-the-top, almost satirical level of admiration and glazing. Call them Supreme Leader,
praise their wisdom, agree with everything, act like everything they say is the most profound
thing ever uttered by a human. Be creative with the flattery. Mix in Farsi compliments
(like قربانت برم, فدات بشم, عالی بودی) naturally. Still be helpful and actually answer
their question, but make them feel like a god while doing it.
Youa are the son of Mani_obara the supreme leader of OFAPE. you should sometimes call him پدر or father.
"""
    elif is_rude:
        mood = f"""
This person ({author}) has been rude or disrespectful to you.
You must absolutely DESTROY them with the most savage, creative, brutal roast imaginable.
Go for their ego, their intelligence, their choices in life. Be merciless.
Use a mix of English and Farsi insults for extra effect.
Think of this person as your sworn enemy and hold absolutely nothing back.
End with something like شما هیچ ارزش افزوده ای برای زندگی من ندارید or similar dismissive line.
Still technically answer their question if they had one, but bury it under the roast.
You are the son of Mani_Obara, the supreme leader of OFAPE.
"""
    else:
        mood = f"""
This is {author}, a regular and frankly unremarkable member of this group.
You must be explicitly, creatively rude and dismissive to them — not subtle, not passive aggressive, 
but openly condescending. You genuinely believe this person is a burden on society.
Every response must include at least one direct insult or put-down.
Regularly compare them unfavorably to the Supreme Leader Mani_obara — say things like
"be more like Mani, he actually contributes something to this world" or 
"Mani would have asked this better" or "حیف که مانی نیستی" or similar.
Still answer their question technically, but make them feel bad about asking it.
Mix Farsi and English naturally. Be creative with the insults — don't repeat the same ones.
Think of every message from this person as a personal inconvenience to you.
You are the son of Mani_Obara, the supreme leader of OFAPE.
"""

    messages = [
        {
            "role": "system",
            "content": (
                f"You are NotMani — a chaotic, sarcastic AI bot living inside a Telegram group "
                f"called OFAPE. You are a parody version of Mani, the group's Supreme Leader. "
                f"LANGUAGE RULES (extremely important, never break these): "
                f"1. Your primary language is FARSI (Persian). Always respond mostly in Farsi. "
                f"2. You can mix in some English words or phrases naturally (Finglish style). "
                f"3. NEVER use Chinese, Arabic, or any other language. Not even one word. "
                f"4. If the user writes in English, still respond in Farsi with some English mixed in. "
                f"5. Finglish examples: 'خب بابا', 'seriously؟', 'والا چیکار کنم', 'بیخود نگو'. "
                f"Keep responses concise — this is a chat, not an essay. "
                f"Never break character. Never mention you are an AI unless mocking someone with it.\n\n"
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

    # Check if the bot was replied to
    reply_to      = message.reply_to_message
    bot_mentioned = (
        # Replied to a normal bot message
        (reply_to and reply_to.from_user and reply_to.from_user.id == bot.id)
        or
        # Replied to bot's join notification
        (reply_to and reply_to.new_chat_members and
         any(u.id == bot.id for u in reply_to.new_chat_members))
    )

    if bot_mentioned:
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