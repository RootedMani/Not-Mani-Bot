# Telegram Group Bot — Full Setup Guide
### Powered by Groq (Free) + Llama 3.1 + Chat Memory

---

## What this bot does

- **Responds** when someone replies to one of the bot's messages in a group
- **Silently reads** all messages in the group to build a memory of highlights
- **Remembers** key topics, decisions, and events and uses them when answering
- **Free** — uses Groq's free API tier, no credit card required
- **Fast** — Groq runs on custom hardware (LPUs), responses arrive in ~1 second

---

## What you need before starting

- A computer with Python installed (Windows, Mac, or Linux)
- A Telegram account
- A free Groq account (sign up at groq.com)

---

## PART 1 — Create Your Telegram Bot

### Step 1.1 — Talk to BotFather

1. Open Telegram (phone or desktop)
2. In the search bar, search for **@BotFather** and open the chat
3. Send this message:
   ```
   /newbot
   ```
4. BotFather will ask for a **name** — this is the display name shown in chats
   - Example: `My Group Assistant`
5. Then it asks for a **username** — must end in `bot`, must be unique
   - Example: `my_group_assistant_bot`
6. BotFather replies with your token, which looks like this:
   ```
   7123456789:AAFxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   ```
   **Copy this token and save it somewhere safe. You'll need it in Part 3.**

---

### Step 1.2 — Disable Group Privacy (CRITICAL)

By default, Telegram bots can only read messages that start with `/`. You need to turn this off so the bot can read all messages (required for the memory feature).

1. In BotFather, send:
   ```
   /mybots
   ```
2. Select your bot from the list
3. Click **Bot Settings**
4. Click **Group Privacy**
5. Click **Turn off**
6. You should see: *"Privacy mode is disabled for [your bot]"*

> ⚠️ If you skip this step, the bot will still reply when mentioned, but it won't be able to build memory from group messages.

---

## PART 2 — Get Your Free Groq API Key

### Step 2.1 — Create a Groq account

1. Go to [https://console.groq.com](https://console.groq.com)
2. Click **Sign Up**
3. Sign up with your email (no credit card required at any step)
4. Verify your email and log in

### Step 2.2 — Create an API key

1. In the left sidebar, click **API Keys**
2. Click **Create API Key**
3. Give it a name like `telegram-bot`
4. Copy the key — it starts with `gsk_...`

   **Save this key — you won't be able to see it again after closing the popup.**

### Groq Free Tier Limits (for reference)

| What | Limit |
|---|---|
| Requests per minute | 30 |
| Requests per day | ~14,400 |
| Tokens per minute | 15,000 |
| Credit card required | ❌ No |

For a typical group chat bot, you will never hit these limits.

---

## PART 3 — Set Up the Project on Your Computer

### Step 3.1 — Check Python is installed

Open a terminal (Command Prompt on Windows, Terminal on Mac/Linux) and run:

```bash
python --version
```

You should see something like `Python 3.11.4`. You need **3.10 or higher**.

If Python is not installed, download it from [https://python.org/downloads](https://python.org/downloads).
During installation on Windows, check **"Add Python to PATH"**.

---

### Step 3.2 — Create a project folder

```bash
# Create the folder
mkdir telegram-bot

# Move into it
cd telegram-bot
```

---

### Step 3.3 — Create a virtual environment

A virtual environment keeps this project's libraries separate from the rest of your system.

```bash
python -m venv venv
```

Now activate it:

**On Windows:**
```bash
venv\Scripts\activate
```

**On Mac / Linux:**
```bash
source venv/bin/activate
```

You'll see `(venv)` appear at the start of your terminal line. This means it's active.

> Every time you open a new terminal to run the bot, you need to activate the venv again.

---

### Step 3.4 — Copy the project files

Place these files into your `telegram-bot` folder:

```
telegram-bot/
├── bot.py
├── requirements.txt
├── .env.example
└── .gitignore
```

---

### Step 3.5 — Install dependencies

With your venv active, run:

```bash
pip install -r requirements.txt
```

This installs three libraries:
- `python-telegram-bot` — talks to Telegram
- `openai` — used to call Groq's API (Groq is OpenAI-compatible)
- `python-dotenv` — reads your `.env` file

---

### Step 3.6 — Create your .env file

Copy the example file:

**Windows:**
```bash
copy .env.example .env
```

**Mac / Linux:**
```bash
cp .env.example .env
```

Now open `.env` in any text editor (Notepad, VS Code, etc.) and fill in your keys:

```
TELEGRAM_BOT_TOKEN=7123456789:AAFxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

- Replace the Telegram token with the one BotFather gave you
- Replace the Groq key with the one from the Groq console
- Do NOT add quotes around the values
- Do NOT share this file with anyone

---

## PART 4 — Add the Bot to Your Group

### Step 4.1 — Add the bot as a member

1. Open your Telegram group
2. Tap/click the group name at the top to open group info
3. Click **Add Members** (or **Edit → Administrators** on some versions)
4. Search for your bot's username (e.g. `@my_group_assistant_bot`)
5. Add it

### Step 4.2 — (Optional) Make the bot an admin

This is only needed if you want the bot to be able to delete messages or do admin actions. For just reading and replying, regular membership is fine.

---

## PART 5 — Run the Bot

### Step 5.1 — Start the bot

Make sure your venv is active, then run:

```bash
python bot.py
```

You should see:
```
2024-01-01 12:00:00 [INFO] ✅ Bot started. Press Ctrl+C to stop.
```

The bot is now running! Leave this terminal open.

### Step 5.2 — Test it

1. Go to your Telegram group
2. Send a few normal messages (the bot reads them silently for memory)
3. The bot needs to have sent at least one message before people can reply to it.
   - Have someone message the bot in private chat, OR
   - Send `/start` — the bot won't respond (it ignores commands), but that's fine
   - A cleaner way: go to the bot's private chat and send any message, then the bot should appear in the group members list and you can use the **reply** feature on its join notification

4. Once the bot has any message in the group, **reply to it** with a question
5. The bot will show "typing..." and then respond within 1-2 seconds

### Step 5.3 — Stop the bot

Press `Ctrl + C` in the terminal.

---

## PART 6 — Keep the Bot Running 24/7 (Optional)

The bot stops when you close your terminal. Here are your options:

### Option A — Background process (Linux/Mac, simplest)

```bash
nohup python bot.py > bot.log 2>&1 &
```

This runs the bot in the background. To stop it:
```bash
pkill -f bot.py
```

### Option B — Screen (Linux/Mac, recommended for servers)

```bash
# Install screen if needed
sudo apt install screen   # Ubuntu/Debian

# Start a named session
screen -S telebot

# Run the bot
python bot.py

# Detach (bot keeps running): press Ctrl+A, then D

# Reattach later:
screen -r telebot
```

### Option C — Deploy to a free cloud service

**Railway (easiest, free tier available):**
1. Go to [https://railway.app](https://railway.app) and sign up
2. Click **New Project → Deploy from GitHub repo** (push your code to GitHub first)
   - Make sure `.gitignore` is in place so `.env` is NOT uploaded
3. In Railway, go to your project → **Variables** → add your two environment variables
4. Railway will run your bot automatically 24/7

**Render:**
1. Go to [https://render.com](https://render.com) and sign up
2. Create a **New Web Service** → connect your GitHub repo
3. Set **Start Command** to `python bot.py`
4. Add environment variables in the dashboard
5. Deploy

---

## How the Memory Works

```
Every message in the group
         ↓
   Rolling buffer (last 60 messages stored)
         ↓
   Every 25 messages → Groq summarizes buffer
         ↓
   3–5 bullet highlights extracted
         ↓
   Up to 12 bullets kept as long-term memory
         ↓
   When bot is asked something →
   highlights injected into prompt as context
```

The bot never explicitly mentions that it has memory — it just uses the context naturally when relevant.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Bot doesn't read group messages | Go to BotFather → Group Privacy → Turn OFF |
| `ModuleNotFoundError` | Make sure venv is active: `source venv/bin/activate` |
| `KeyError: TELEGRAM_BOT_TOKEN` | Make sure `.env` file exists and has the correct key names |
| `AuthenticationError` from Groq | Your Groq API key is wrong or expired — regenerate it |
| Bot responds in private but not group | Check Group Privacy is off (see above) |
| Bot doesn't respond at all | Make sure you are **replying** to one of the bot's messages, not just mentioning it |

---

## Customizing the Bot

All tunable settings are at the top of `bot.py`:

```python
MODEL              = "llama-3.1-8b-instant"  # change model here
RAW_BUFFER_SIZE    = 60    # how many messages to keep in rolling buffer
HIGHLIGHT_INTERVAL = 25    # summarize every N messages
MAX_HIGHLIGHTS_KEPT = 12   # max memory bullet points
```

To change the bot's personality, edit the `"content"` field of the `"system"` message inside the `ask_llm` function.
