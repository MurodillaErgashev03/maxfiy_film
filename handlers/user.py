import logging

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import config
from database import queries
from keyboards.admin import admin_main_menu
from keyboards.user import (
    cancel_keyboard,
    episode_list_keyboard,
    subscription_keyboard,
    user_main_menu,
)
from services import subscription as sub_service
from services.auth import is_admin

from .states import Contact

router = Router(name="user")
logger = logging.getLogger(__name__)


MENU_BUTTONS = {
    "🔎 Kod orqali qidirish",
    "📩 Murojaat yuborish",
    "ℹ️ Yordam",
    "🏠 Asosiy menyu",
    "🏠 Bosh menyu",
    "❌ Bekor qilish",
    # Admin menu buttons
    "🎬 Kino",
    "🎬 Kino qo'shish",
    "🎬 Kino joylash",
    "🗑 Kinoni o'chirish",
    "🛠 Kinoni tahrirlash",
    "📺 Serialga qism qo'shish",
    "👥 Adminlar",
    " Adminlar",
    "📋 Adminlar ro'yxati",
    "➕ Admin qo'shish",
    "⬅️ Adminlar menyusi",
    "📊 Statistika",
    "📢 Reklama yuborish",
    "📩 Murojaatlar",
    "📡 Kanallar / Platformalar",
    "🔒 Majburiy obuna",
    "📢 Kanalga joylash",
    "Adminlar",
}


SECONDARY_GATE_TEXT = (
    "<b>Qo'shimcha obuna kerak</b>\n\n"
    "Davom etish uchun quyidagi sahifalarga obuna bo'ling, keyin "
    "<b>Tekshirish</b> tugmasini bosing."
)


async def prompt_secondary_subscription(
    message: Message, bot: Bot, user_id: int | None = None
) -> bool:
    if config.SECONDARY_SUBSCRIPTION_AFTER_CODES <= 0:
        return False

    user_id = user_id or message.from_user.id
    count = await queries.get_code_search_count(user_id)
    if count < config.SECONDARY_SUBSCRIPTION_AFTER_CODES:
        return False

    missing = await sub_service.get_unsubscribed(
        bot, user_id, subscription_level=2
    )
    if not missing:
        return False

    await message.answer(
        SECONDARY_GATE_TEXT,
        reply_markup=subscription_keyboard(missing, 2),
    )
    return True


async def prompt_secondary_subscription_if_reached(
    message: Message, bot: Bot, count: int, user_id: int | None = None
) -> None:
    if count < config.SECONDARY_SUBSCRIPTION_AFTER_CODES:
        return

    user_id = user_id or message.from_user.id
    missing = await sub_service.get_unsubscribed(
        bot, user_id, subscription_level=2
    )
    if missing:
        await message.answer(
            SECONDARY_GATE_TEXT,
            reply_markup=subscription_keyboard(missing, 2),
        )


@router.message(CommandStart())
async def cmd_start(message: Message, bot: Bot, state: FSMContext, command: CommandObject) -> None:
    await state.clear()
    user = message.from_user
    await queries.add_user(user.id, user.username, user.full_name)

    # --- Deep link: /start code_XXX ---
    deep_link_code = None
    if command.args:
        args = command.args.strip()
        if args.startswith("code_"):
            deep_link_code = args[5:]  # strip "code_" prefix

    if await is_admin(user.id) and not deep_link_code:
        await message.answer(
            "👑 <b>Admin panel</b>\nQuyidagi bo'limlardan birini tanlang:",
            reply_markup=admin_main_menu(),
        )
        return

    missing = await sub_service.get_unsubscribed(bot, user.id, subscription_level=1)
    if missing:
        await message.answer(
            "📌 <b>Iltimos quyidagi sahifalarga obuna bo'ling:</b>\n\n"
            "Obuna bo'lgach <b>✅ Tekshirish</b> tugmasini bosing.",
            reply_markup=subscription_keyboard(missing, 1),
        )
        return

    if await prompt_secondary_subscription(message, bot, user.id):
        return

    # --- If deep link code exists, send the cartoon directly ---
    if deep_link_code:
        cartoon = await queries.get_cartoon_by_code(deep_link_code)
        if not cartoon:
            await message.answer(
                "❌ Bunday kodli kino topilmadi.",
                reply_markup=user_main_menu(),
            )
            return

        await queries.increment_views(cartoon["id"])
        code_count = await queries.increment_code_search_count(user.id)

        if cartoon["is_serial"]:
            episodes = await queries.list_episodes(cartoon["id"])
            if not episodes:
                await message.answer(
                    f"📺 <b>{cartoon['title']}</b>\n\nHozircha qismlar qo'shilmagan.",
                    reply_markup=user_main_menu(),
                )
                return
            caption = (
                f"📺 <b>{cartoon['title']}</b>\n\n"
                f"{cartoon['description'] or ''}\n\n"
                f"Quyidagi qismlardan birini tanlang:"
            )
            await message.answer(
                caption, reply_markup=episode_list_keyboard(cartoon["id"], episodes)
            )
            await prompt_secondary_subscription_if_reached(message, bot, code_count)
            return

        if not cartoon["file_id"]:
            await message.answer(
                "⚠️ Bu kinoga video biriktirilmagan.",
                reply_markup=user_main_menu(),
            )
            return
        desc = cartoon['description'] or ''
        if cartoon['caption']:
            caption = f"🎬 <b>{cartoon['title']}</b>\n\n{desc}\n\n{cartoon['caption']}"
        else:
            caption = f"🎬 <b>{cartoon['title']}</b>\n\n{desc}"
        await message.answer_video(video=cartoon["file_id"], caption=caption)
        await prompt_secondary_subscription_if_reached(message, bot, code_count)
        return

    await message.answer(
        "👋 <b>Xush kelibsiz!</b>\n\nKino kodini yuboring — men topib beraman 🎬",
        reply_markup=user_main_menu(),
    )


@router.message(F.text == "🔎 Kod orqali qidirish")
async def ask_code(message: Message) -> None:
    await message.answer("🔑 Kino kodini yuboring:", reply_markup=cancel_keyboard())


@router.message(F.text == "ℹ️ Yordam")
async def help_cmd(message: Message) -> None:
    await message.answer(
        "ℹ️ <b>Yordam</b>\n\n"
        "• Kino <b>kodini</b> yuboring — men topib beraman.\n"
        "• Agar serial bo'lsa — qismlar ro'yxati chiqadi.\n"
        "• Muammo bo'lsa <b>📩 Murojaat yuborish</b> tugmasini bosing."
    )


@router.message(F.text == "📩 Murojaat yuborish")
async def contact_start(message: Message, state: FSMContext) -> None:
    await state.set_state(Contact.text)
    await message.answer(
        "📩 Xabaringizni yuboring. Admin tez orada javob beradi.",
        reply_markup=cancel_keyboard(),
    )


@router.message(Contact.text, F.text & ~F.text.in_(MENU_BUTTONS))
async def contact_receive(message: Message, state: FSMContext) -> None:
    await queries.add_message(message.from_user.id, message.text)
    await state.clear()
    await message.answer(
        "✅ Xabaringiz qabul qilindi. Rahmat!", reply_markup=user_main_menu()
    )


# Free-text lookup. Exclude menu buttons and admin users so nav presses
# never become a "code not found" reply.
@router.message(F.text & ~F.text.startswith("/") & ~F.text.in_(MENU_BUTTONS))
async def search_by_code(message: Message, bot: Bot) -> None:
    if await is_admin(message.from_user.id):
        return
    if await prompt_secondary_subscription(message, bot):
        return
    code = (message.text or "").strip()
    if not code:
        return

    cartoon = await queries.get_cartoon_by_code(code)
    if not cartoon:
        await message.answer("❌ Bunday kodli kino topilmadi. Kodingizni tekshiring.")
        return

    await queries.increment_views(cartoon["id"])
    code_count = await queries.increment_code_search_count(message.from_user.id)

    if cartoon["is_serial"]:
        episodes = await queries.list_episodes(cartoon["id"])
        if not episodes:
            await message.answer(
                f"📺 <b>{cartoon['title']}</b>\n\nHozircha qismlar qo'shilmagan."
            )
            await prompt_secondary_subscription_if_reached(message, bot, code_count)
            return
        caption = (
            f"📺 <b>{cartoon['title']}</b>\n\n"
            f"{cartoon['description'] or ''}\n\n"
            f"Quyidagi qismlardan birini tanlang:"
        )
        await message.answer(
            caption, reply_markup=episode_list_keyboard(cartoon["id"], episodes)
        )
        await prompt_secondary_subscription_if_reached(message, bot, code_count)
        return

    if not cartoon["file_id"]:
        await message.answer("⚠️ Bu kinoga video biriktirilmagan.")
        await prompt_secondary_subscription_if_reached(message, bot, code_count)
        return
    desc = cartoon['description'] or ''
    if cartoon['caption']:
        caption = f"🎬 <b>{cartoon['title']}</b>\n\n{desc}\n\n{cartoon['caption']}"
    else:
        caption = f"🎬 <b>{cartoon['title']}</b>\n\n{desc}"
    await message.answer_video(video=cartoon["file_id"], caption=caption)
    await prompt_secondary_subscription_if_reached(message, bot, code_count)


@router.callback_query(F.data.startswith("ep:"))
async def send_episode(callback: CallbackQuery, bot: Bot) -> None:
    if await prompt_secondary_subscription(callback.message, bot, callback.from_user.id):
        await callback.answer("Avval obunani tasdiqlang", show_alert=True)
        return

    try:
        _, cartoon_id, ep_num = callback.data.split(":")
        episode = await queries.get_episode(int(cartoon_id), int(ep_num))
    except (ValueError, TypeError):
        await callback.answer("Noto'g'ri so'rov", show_alert=True)
        return

    if not episode:
        await callback.answer("Qism topilmadi", show_alert=True)
        return
    caption = episode["caption"] or f"📺 {ep_num}-qism"
    await callback.message.answer_video(video=episode["file_id"], caption=caption)
    await callback.answer()
