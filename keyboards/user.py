from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)


def user_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔎 Kod orqali qidirish")],
            [KeyboardButton(text="📩 Murojaat yuborish"), KeyboardButton(text="ℹ️ Yordam")],
        ],
        resize_keyboard=True,
    )


def subscription_keyboard(subscriptions: list, subscription_level: int = 1) -> InlineKeyboardMarkup:
    rows = []
    for sub in subscriptions:
        if sub["type"] == "channel":
            text = f"📢 {sub['title']}"
        elif sub["type"] == "group":
            text = f"👥 {sub['title']}"
        elif sub["type"] == "bot":
            text = f"🤖 {sub['title']}"
        elif sub["type"] == "url":
            text = f"🔗 {sub['title']}"
        else:
            text = f"📸 {sub['title']}"
        rows.append([InlineKeyboardButton(text=text, url=sub["link"])])
    rows.append(
        [
            InlineKeyboardButton(
                text="✅ Tekshirish",
                callback_data=f"check_subs:{subscription_level}",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def episode_list_keyboard(cartoon_id: int, episodes: list) -> InlineKeyboardMarkup:
    rows = []
    row = []
    for ep in episodes:
        row.append(
            InlineKeyboardButton(
                text=f"{ep['episode_number']}-qism",
                callback_data=f"ep:{cartoon_id}:{ep['episode_number']}",
            )
        )
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
        resize_keyboard=True,
    )
