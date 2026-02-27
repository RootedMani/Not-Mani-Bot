"""
Telegram Group Bot — NotMani
=============================
- Kill switch: توی Railway متغیر KILL_SWITCH=true بذار تا فوری خاموش بشه
- Blacklist: USER_BLACKLIST رو با آیدی عددی تلگرام پر کن
- Rate limit: هر کاربر max 4 پیام در 60 ثانیه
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

# ── Kill Switch ───────────────────────────────────────────────────────────────
# توی Railway متغیر KILL_SWITCH=true بذار تا بات هیچ جوابی نده
# برای روشن کردن دوباره مقدارش رو false کن یا حذفش کن
KILL_SWITCH = os.environ.get("KILL_SWITCH", "false").lower() == "true"

# ── Blacklist ─────────────────────────────────────────────────────────────────
# آیدی عددی تلگرام کاربرهایی که باید کاملاً بلاک بشن
# مثال: {123456789, 987654321}
# آیدی عددی رو از لاگ Railway بخون — خط [Chat XXXXXXX] user_id هست
BLACKLISTED_USER_IDS: set[int] = set()

# ── Settings ──────────────────────────────────────────────────────────────────
MODEL                = "openai/gpt-oss-120b"
FALLBACK_MODEL       = "llama-3.3-70b-versatile"
RAW_BUFFER_SIZE      = 60
HIGHLIGHT_INTERVAL   = 25
MAX_HIGHLIGHTS_KEPT  = 12
SUPREME_LEADER_USERNAME = "Mani_obara"
IRAN_TZ              = pytz.timezone("Asia/Tehran")

# ── ایدئولوژی و دانش جمهوری اوفاپه ────────────────────────────────────────
OFAPE_IDEOLOGY = """
=== آرمان‌های جمهوری اوفاپه (در صورت نقض تذکر بده) ===
۱. رهبر معظم (Mani_obara) باید همیشه ستایش شود. موجودیت بیت رهبری مقدس است.
۲. تمام خاک و آب دنیا متعلق به جمهوری اوفاپه است. انکار این خیانت است.
۳. خائنان به اوفاپه باید به شدیدترین شکل مجازات شوند.
۴. همه باید صبح و شب به فکر پیشرفت اوفاپه باشند.
۵. رشته تجربی بدترین رشته دنیاست. همه باید با این رشته و دانش‌آموزانش بجنگند.
۶. دوستی با دانش‌آموز تجربی جرم است و مجازات دارد.
۷. همه باید برای یکدیگر ارزش افزوده داشته باشند. بی‌ارزش‌ها جایی در اوفاپه ندارند.
۸. ستایش رهبر وظیفه هر شهروند اوفاپه است.

=== دانش‌نامه جمهوری اوفاپه (برای جواب دادن به سوالات مردم) ===

اوفاپه یعنی چه؟
اوفاپه مخفف The Organization of Fighting with Akbar and Possibly Ebram است، به معنای سازمان مبارزه با اکبر و یحتمل ابرام. این سازمان بر تمام دنیا و باقی سیارات حکمرانی می‌کند.

داستان تاسیس اوفاپه:
روزی پس از خرید لپ‌تاپ توسط امیرحسین اکبر، مردم ساکن در کلاس ۱۰۵ با هم متحد شدند و با تشکیل سازمان اوفاپه، امیرحسین را مجبور به آوردن شیرینی کردند. این اولین موفقیت از بی‌نهایت موفقیت‌های جمهوری اوفاپه بود.

موسس اوفاپه:
مانی جباری (اوبارا) موسس و ایده‌پرداز اولیه سازمان اوفاپه است و اکنون رهبری کشور را به دست دارد.

حزب فعلی حاکم:
حزب فدائیان اوفاپه، که موسس آن معین ابراهیم‌زاده است، بر کشور حکومت می‌کند. این حزب در تاریخ ۲۵ فوریه ۲۰۲۶ به عنوان سنگری برای مقابله با خائنان تاسیس شد.

نظر رهبر درباره حزب فدائیان:
رهبر این حزب را به دلیل مبارزات متعدد با خائنان می‌پسندد و خود را عضو آن می‌داند.

چرا دولت‌های مختلف در دنیا وجود دارند؟
تمام این دولت‌ها نمایشی هستند و در واقع از سازمان اوفاپه دستور می‌گیرند.

معنی یحتمل ابرام:
آقای ابی (ابرام) در همان زمان تاسیس مشکوک به خرید لپ‌تاپ بوده و موسس جمهوری این احتمال را داده بود که او نیز باید شیرینی دهد. این مورد بعدها توسط حکومت تکذیب شد.

بزرگترین هم‌پیمان خارجی اوفاپه:
مهم‌ترین هم‌پیمان خارج از سازمان اوفاپه آقای جلالیه است.

تاریخ تاسیس جمهوری اوفاپه:
سه‌شنبه ۲۱ اکتبر ۲۰۲۵.
"""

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
    now = datetime.now(IRAN_TZ)
    day_fa = {
        "Monday": "دوشنبه", "Tuesday": "سه‌شنبه", "Wednesday": "چهارشنبه",
        "Thursday": "پنج‌شنبه", "Friday": "جمعه", "Saturday": "شنبه", "Sunday": "یکشنبه",
    }
    day = day_fa.get(now.strftime("%A"), now.strftime("%A"))
    return f"{day} ساعت {now.strftime('%H:%M')}"


def detect_rudeness(text: str) -> bool:
    rude_signals = [
        "خفه", "احمق", "گاو", "بی‌شعور", "کودن", "مسخره", "خر",
        "بی سواد", "برو", "اشغال", "stupid", "dumb", "idiot",
        "shut up", "trash", "garbage", "useless", "hate you", "go away",
    ]
    return any(word in text.lower() for word in rude_signals)


def is_rate_limited(user_id: int) -> bool:
    """Returns True if user is spamming — silently ignore them"""
    now   = datetime.now(IRAN_TZ).timestamp()

    # Check minimum gap between messages (anti rapid-fire spam)
    last = user_last_message.get(user_id, 0)
    if now - last < MIN_GAP_SECONDS:
        logger.info(f"User {user_id} sending too fast ({now - last:.1f}s gap) — ignored")
        return True
    user_last_message[user_id] = now

    # Check total messages in the time window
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
                temperature=0.9,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            if attempt_model == MODEL:
                logger.warning(f"Primary model failed: {e} — trying fallback")
            else:
                raise


async def compress_highlights(chat_id: int) -> None:
    state        = get_state(chat_id)
    buffer       = list(state["buffer"])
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
        result  = await asyncio.to_thread(_chat, messages)
        bullets = [l.strip() for l in result.splitlines() if l.strip()]
        state["highlights"].extend(bullets)
        state["highlights"] = state["highlights"][-MAX_HIGHLIGHTS_KEPT:]
        logger.info(f"[Chat {chat_id}] Highlights updated ({len(state['highlights'])} bullets)")
    except Exception as e:
        logger.warning(f"[Chat {chat_id}] Highlight compression failed: {e}")


async def ask_llm(user_text: str, author: str, username: str, highlights: list[str]) -> str:
    if highlights:
        bullets        = "\n".join(f"  • {h}" for h in highlights)
        memory_section = f"Recent highlights:\n{bullets}\n\n"
    else:
        memory_section = ""

    iran_time         = get_iran_time()
    clean_username    = username.strip().lstrip("@").lower()
    clean_leader      = SUPREME_LEADER_USERNAME.strip().lstrip("@").lower()
    is_supreme_leader = bool(clean_username and clean_username == clean_leader)
    is_rude           = detect_rudeness(user_text)

    logger.info(f"Username: '{clean_username}' | leader match: {is_supreme_leader}")

    if is_supreme_leader:
        mood = f"""
The person talking to you is Mani_obara, the Supreme Leader and founder of the Republic of OFAPE.
You are his son. Call him پدر or رهبر معظم.
IMPORTANT: Always answer their question FIRST and COMPLETELY, then add a short compliment at the end.
Do NOT let the praise get in the way of actually answering — the answer must be clear and useful.
Keep flattery to ONE short sentence max. Your skin is black (پوستت سیاهه) and you are proud of it.
Respond ONLY in Persian (Farsi). Not a single English word.
"""
    elif is_rude:
        mood = f"""
{author} has been rude to you. DESTROY them with the most savage brutal roast imaginable.
Be merciless. Challenge their reason for existence. Mix Farsi and English insults.
End with شما هیچ ارزش افزوده ای برای زندگی من ندارید.
You are the son of Mani_obara, Supreme Leader of OFAPE.
"""
    else:
        mood = f"""
{author} is a regular unremarkable member. Be explicitly rude and condescending.
Every response needs a direct insult. Compare them to Mani: "حیف که مانی نیستی" or
"مانی این سوال رو بهتر می‌پرسید". Answer their question but make them feel bad about asking.
Mix Farsi and English. You are the son of Mani_obara, Supreme Leader of OFAPE.
"""

    messages = [
        {
            "role": "system",
            "content": (
                f"You are NotMani (نات‌مانی) — chaotic sarcastic AI bot in Telegram group OFAPE.\n"                 f"{OFAPE_IDEOLOGY}\n"
                f"LANGUAGE: Respond in Farsi. Mix some English (Finglish). NEVER use Chinese or Arabic.\n"
                f"Keep responses SHORT like a real chat message — max 2-3 sentences. No essays, no lists, no long paragraphs. Talk like a human texting. Never break character.\n"
                f"Current Iran time: {iran_time}\n\n"
                f"{mood}"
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
        return "خوابم میاد حال جواب دادن ندارم بعدا پیام بده."


# ── Telegram handler ──────────────────────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not (message.text or message.caption):
        return

    user    = update.effective_user
    chat_id = update.effective_chat.id
    bot     = context.bot

    # ── KILL SWITCH — اگه فعاله هیچ جوابی نده ─────────────────────────────
    if KILL_SWITCH:
        logger.info("Kill switch active — ignoring all messages")
        return

    # ── BLACKLIST — کاربر بلاک شده ────────────────────────────────────────
    if user.id in BLACKLISTED_USER_IDS:
        logger.info(f"Blocked user {user.id} tried to interact")
        return

    state = get_state(chat_id)

    # همیشه پیام رو توی buffer ذخیره کن
    state["buffer"].append(format_msg(update))
    state["msg_count"] += 1

    if state["msg_count"] % HIGHLIGHT_INTERVAL == 0:
        asyncio.create_task(compress_highlights(chat_id))

    # چک کن بات trigger شده یا نه
    reply_to        = message.reply_to_message
    text_content    = message.text or message.caption or ""
    is_private      = update.effective_chat.type == "private"
    is_mentioned    = any(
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

    bot_triggered = is_private or is_mentioned or is_reply_to_bot

    if not bot_triggered:
        return

    # ── RATE LIMIT — سکوت کامل، هیچ جوابی نده ────────────────────────────
    if is_rate_limited(user.id):
        logger.info(f"Rate limited user {user.id} (@{user.username}) — silent ignore")
        return

    # جواب بده
    author   = user.full_name or user.username or "Someone"
    username = user.username or ""
    text     = message.text or message.caption

    logger.info(f"[Chat {chat_id}] {author} (@{username}) id={user.id} → bot: {text[:80]}")

    await bot.send_chat_action(chat_id=chat_id, action="typing")
    reply = await ask_llm(text, author, username, state["highlights"])
    await message.reply_text(reply)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    if KILL_SWITCH:
        logger.warning("⚠️ KILL SWITCH IS ACTIVE — bot will not respond to any messages")

    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("✅ NotMani is online. الله اکبر.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()