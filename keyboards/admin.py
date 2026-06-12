from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)


def admin_main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎬 Kino"), KeyboardButton(text="👥 Adminlar")],
            [KeyboardButton(text="📊 Statistika"), KeyboardButton(text="📢 Reklama yuborish")],
            [KeyboardButton(text="📩 Murojaatlar"), KeyboardButton(text="🔒 Majburiy obuna")],
            [KeyboardButton(text="📢 Kanalga joylash"), KeyboardButton(text="🏠 Asosiy menyu")],
        ],
        resize_keyboard=True,
    )


def cartoon_submenu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎬 Kino joylash")],
            [KeyboardButton(text="🗑 Kinoni o'chirish"), KeyboardButton(text="🛠 Kinoni tahrirlash")],
            [KeyboardButton(text="📺 Serialga qism qo'shish")],
            [KeyboardButton(text="🏠 Bosh menyu")],
        ],
        resize_keyboard=True,
    )


def watch_button_keyboard(bot_username: str, cartoon_code: str, button_text: str = "Tomosha qilish ✅") -> InlineKeyboardMarkup:
    """Inline button with deep link: clicking opens the bot and sends the cartoon."""
    deep_link_url = f"https://t.me/{bot_username}?start=code_{cartoon_code}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=button_text, url=deep_link_url)]
        ]
    )


def admins_submenu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Adminlar ro'yxati")],
            [KeyboardButton(text="➕ Admin qo'shish")],
            [KeyboardButton(text="🏠 Asosiy menyu")],
        ],
        resize_keyboard=True,
    )


def cartoon_type_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎞 Oddiy", callback_data="ctype:single"),
                InlineKeyboardButton(text="📺 Serial", callback_data="ctype:serial"),
            ]
        ]
    )


def subscription_type_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Telegram kanal", callback_data="stype:channel")],
            [InlineKeyboardButton(text="👥 Telegram guruh", callback_data="stype:group")],
            [InlineKeyboardButton(text="🤖 Telegram bot", callback_data="stype:bot")],
            [InlineKeyboardButton(text="📸 Instagram", callback_data="stype:instagram")],
            [InlineKeyboardButton(text="🔗 Boshqa URL (sayt, YouTube...)", callback_data="stype:url")],
        ]
    )


def subscription_level_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="1-daraja: startdagi obuna", callback_data="slevel:1")],
            [InlineKeyboardButton(text="2-daraja: koddan keyingi obuna", callback_data="slevel:2")],
        ]
    )


def subscription_list_keyboard(subs: list) -> InlineKeyboardMarkup:
    rows = []
    for s in subs:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{s['subscription_level']}-daraja: {s['title']}",
                    callback_data=f"sub:view:{s['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="➕ Yangi qo'shish", callback_data="sub:new")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def subscription_actions_keyboard(sub_id: int, is_active: int, level: int, target_count: int | None = None) -> InlineKeyboardMarkup:
    toggle_text = "🔴 O'chirish" if is_active else "🟢 Yoqish"
    level_text = "📊 2-darajaga o'tkazish" if level == 1 else "📊 1-darajaga o'tkazish"
    level_callback = f"sub:level:{sub_id}:2" if level == 1 else f"sub:level:{sub_id}:1"

    rows = [
        [InlineKeyboardButton(text=toggle_text, callback_data=f"sub:toggle:{sub_id}")],
        [InlineKeyboardButton(text=level_text, callback_data=level_callback)],
    ]

    target_text = f"🎯 Maqsad: {target_count} ta" if target_count else "🎯 Maqsad: Cheklov yo'q"
    rows.append([InlineKeyboardButton(text=target_text, callback_data=f"sub:target:{sub_id}")])

    rows.append([InlineKeyboardButton(text="🗑 O'chirib yuborish", callback_data=f"sub:del:{sub_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="sub:list")])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def admins_list_keyboard(admins: list, super_admin_id: int) -> InlineKeyboardMarkup:
    rows = []
    for a in admins:
        if a["id"] == super_admin_id:
            rows.append([InlineKeyboardButton(text=f"👑 {a['full_name']}", callback_data="noop")])
        else:
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🗑 {a['full_name']}", callback_data=f"admin:del:{a['id']}"
                    )
                ]
            )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_keyboard(action: str, obj_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Ha", callback_data=f"confirm:{action}:{obj_id}"),
                InlineKeyboardButton(text="❌ Yo'q", callback_data="cancel"),
            ]
        ]
    )


def edit_cartoon_keyboard(cartoon_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 Nom", callback_data=f"edit:title:{cartoon_id}")],
            [InlineKeyboardButton(text="🧾 Tavsif", callback_data=f"edit:description:{cartoon_id}")],
            [InlineKeyboardButton(text="🔑 Kod", callback_data=f"edit:code:{cartoon_id}")],
            [InlineKeyboardButton(text="❌ Yopish", callback_data="cancel")],
        ]
    )


def post_channels_keyboard(channels: list) -> InlineKeyboardMarkup:
    rows = []
    for ch in channels:
        rows.append(
            [InlineKeyboardButton(text=f"📢 {ch['title']}", callback_data=f"pch:view:{ch['id']}")]
        )
    rows.append([InlineKeyboardButton(text="➕ Kanal qo'shish", callback_data="pch:add")])
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="pch:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def post_channel_actions_keyboard(channel_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Kino joylash", callback_data=f"pch:post:{channel_id}")],
            [InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"pch:del:{channel_id}")],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="pch:list")],
        ]
    )


def message_actions_keyboard(msg_id: int, user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✉️ Javob berish", callback_data=f"reply:{user_id}:{msg_id}"),
                InlineKeyboardButton(text="✅ O'qildi", callback_data=f"read:{msg_id}"),
            ]
        ]
    )
