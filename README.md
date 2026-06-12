# Multik Bot (Cartoon Manager)

Telegram bot for managing cartoons (single videos and serials) with a full admin panel and a flexible **mandatory subscription** system that supports Telegram channels, Telegram groups, and Instagram links.

Built with **aiogram 3**, **SQLite (aiosqlite)**, FSM, clean architecture.

---

## 📂 File Structure

```
Multik bot/
├── bot.py                    # Entrypoint
├── config.py                 # .env loader
├── requirements.txt
├── .env.example
├── database/
│   ├── __init__.py
│   ├── db.py                 # Connection + schema
│   └── queries.py            # All SQL queries
├── keyboards/
│   ├── __init__.py
│   ├── admin.py              # Admin panel keyboards
│   └── user.py               # User keyboards
├── services/
│   ├── __init__.py
│   ├── auth.py               # is_admin / is_super_admin
│   ├── subscription.py       # Mandatory-subscription checks
│   └── broadcaster.py        # Mass-sending with flood-control
└── handlers/
    ├── __init__.py           # Router aggregation
    ├── states.py             # FSM groups
    ├── subscription.py       # "✅ Tekshirish" gate
    ├── user.py               # /start, search, contact, episodes
    └── admin.py              # Full admin panel
```

---

## ⚙️ Setup

### 1. Clone and install

```bash
cd "Multik bot"
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure `.env`

Copy `.env.example` → `.env` and fill in:

```env
BOT_TOKEN=123456:your_bot_token_here
SUPER_ADMIN_ID=123456789
DATABASE_PATH=database/bot.db
LOG_LEVEL=INFO
```

- `BOT_TOKEN` — from [@BotFather](https://t.me/BotFather).
- `SUPER_ADMIN_ID` — your Telegram numeric ID (get it from [@userinfobot](https://t.me/userinfobot)). The super admin is the only account that can add/remove other admins.

### 3. Run

```bash
python bot.py
```

On first run the bot creates `database/bot.db` automatically.

---

## 👑 Admin Panel

Send `/start` or `/admin` as the super admin to open:

| Button | Action |
| --- | --- |
| 🎬 Kino qo'shish | Add a cartoon (single or serial) |
| 🗑 Kinoni o'chirish | Delete by code |
| 🛠 Kinoni tahrirlash | Edit title / description / code |
| 📺 Serialga qism qo'shish | Add episodes to a serial by code |
| 👤 Admin qo'shish | Promote a user (super admin only) |
| 👥 Adminlar | List admins, remove admins |
| 📊 Statistika | Users, cartoons, admins, messages, subs |
| 📢 Reklama yuborish | Broadcast any message type to all users |
| 📩 Murojaatlar | Inbox; reply directly to user |
| 📡 Kanallar / Platformalar | Same as below |
| 🔒 Majburiy obuna | Manage mandatory-subscription entries |

### Adding a cartoon

1. Press **🎬 Kino qo'shish** → choose **Oddiy** or **Serial**.
2. Enter a unique **code** (users will search with it).
3. Enter title & description.
4. If **Oddiy**: upload the video.
5. If **Serial**: finish, then use **📺 Serialga qism qo'shish** to upload episodes one-by-one.

### Broadcasting

Send any message (text, photo, video, sticker, etc.) — the bot confirms count and then uses `copy_to` so users don't see a "forwarded from" tag. Blocked users are automatically marked.

---

## 🔒 Mandatory Subscription System

### Supported platform types
- **Telegram Channel** → verified via `getChatMember`
- **Telegram Group** → verified via `getChatMember`
- **Instagram** → not verifiable via API; user clicks the link then presses **✅ Tekshirish**

### Adding a requirement
1. Open **🔒 Majburiy obuna** → **➕ Yangi qo'shish**.
2. Pick type (Channel / Group / Instagram).
3. Enter a **title** (shown on the button).
4. Enter the **link**:
   - For Telegram channels/groups: `@username` or `https://t.me/username`.
   - For Instagram: `https://instagram.com/username`.

> **Important for Telegram channels/groups:** the bot must be **admin** in the channel/group so `getChatMember` works. If the bot isn't admin yet, add the requirement anyway — verification starts working the moment you promote the bot.

> **Private invite links (`t.me/+hash`)** cannot be verified via API — they're stored but behave like Instagram (manual check only).

### User flow on `/start`
1. Bot checks every active subscription.
2. If any Telegram requirement is not met (or any Instagram requirement exists on first visit), the user sees:
   - A button for each platform with the appropriate label.
   - A final **✅ Tekshirish** button.
3. On check:
   - Telegram subs are re-verified with `getChatMember`.
   - If all Telegram subs pass, the user enters the bot. Instagram is advisory (user is trusted once they click through).
4. Regular menu messages also go through the gate — a user who leaves a required channel loses access until they rejoin.

### Enabling / disabling
From **🔒 Majburiy obuna**, tap an entry → toggle active state or delete it.

---

## 🗄️ Database Schema

| Table | Purpose |
| --- | --- |
| `users` | Telegram users (auto-created on `/start`) |
| `admins` | Admin IDs (super admin auto-inserted) |
| `cartoons` | Cartoons; `is_serial` flag; optional `file_id` for single cartoons |
| `episodes` | Episodes belonging to serial cartoons |
| `subscriptions` | Mandatory platforms: `type`, `title`, `link`, `chat_id`, `is_active` |
| `messages` | User-to-admin messages (inbox) |

---

## 🧪 Quick manual test

1. Start the bot — you are super admin.
2. Send `/start` → admin menu appears.
3. Add a cartoon with code `001`.
4. Add a Telegram channel as mandatory subscription (after making the bot admin there).
5. From a **different** Telegram account, send `/start` to the bot:
   - You're prompted to subscribe.
   - Subscribe, press **✅ Tekshirish** → main menu appears.
   - Send `001` → cartoon plays.
6. Back as super admin → try **📢 Reklama yuborish**.

---

## 📝 Notes

- Only the **super admin** (`SUPER_ADMIN_ID` in `.env`) can add or remove admins.
- Admins bypass the subscription gate.
- The broadcaster throttles to ~20 msg/s and honours Telegram's `RetryAfter`.
- FSM uses in-memory storage — restart the bot to clear any stuck state. Swap in Redis storage for production scale.
