import logging
from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery

from config import config
from database import queries
from keyboards.admin import (
    admin_main_menu,
    cartoon_submenu,
    admins_submenu,
    cartoon_type_keyboard,
    subscription_level_keyboard,
    subscription_type_keyboard,
    subscription_list_keyboard,
    subscription_actions_keyboard,
    admins_list_keyboard,
    confirm_keyboard,
    edit_cartoon_keyboard,
    message_actions_keyboard,
    watch_button_keyboard,
    post_channels_keyboard,
    post_channel_actions_keyboard,
)
from keyboards.user import cancel_keyboard, user_main_menu
from services.auth import invalidate_admin_cache, is_admin, is_super_admin
from services import broadcaster
from services import subscription as sub_service
from .states import (
    AddCartoon,
    AddEpisode,
    DeleteCartoon,
    EditCartoon,
    AddAdmin,
    Broadcast,
    AddSubscription,
    ReplyToUser,
    PostToChannel,
    AddPostChannel,
)

router = Router(name="admin")
logger = logging.getLogger(__name__)

# Navigation buttons must always win over FSM text-capture handlers, so every
# text-capture filter below excludes this set.
NAV_BUTTONS = frozenset({
    "❌ Bekor qilish",
    "🏠 Asosiy menyu",
    "🏠 Bosh menyu",
    "🎬 Kino",
    "🎬 Kino joylash",
    "👥 Adminlar",
    " Adminlar",
    "Adminlar",
    "📋 Adminlar ro'yxati",
    "Adminlar ro'yxati",
    "➕ Admin qo'shish",
    "Admin qo'shish",
    "⬅️ Adminlar menyusi",
    "Adminlar menyusi",
    "📢 Kanalga joylash",
})
TEXT_INPUT = F.text & ~F.text.in_(NAV_BUTTONS)


# -------- Navigation (must be registered BEFORE any FSM handlers) --------
@router.message(F.text == "❌ Bekor qilish")
async def admin_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    kb = admin_main_menu() if await is_admin(message.from_user.id) else user_main_menu()
    await message.answer("❌ Bekor qilindi.", reply_markup=kb)


@router.message(F.text == "🏠 Asosiy menyu")
async def back_home(message: Message, state: FSMContext) -> None:
    await state.clear()
    if await is_admin(message.from_user.id):
        await message.answer("🏠 Admin panel", reply_markup=admin_main_menu())
    else:
        await message.answer("🏠 Asosiy menyu", reply_markup=user_main_menu())


@router.message(F.text == "🏠 Bosh menyu")
async def back_to_admin_main(message: Message, state: FSMContext) -> None:
    await state.clear()
    if await is_admin(message.from_user.id):
        await message.answer("🏠 Admin panel", reply_markup=admin_main_menu())
    else:
        await message.answer("🏠 Asosiy menyu", reply_markup=user_main_menu())


@router.message(F.text == "🎬 Kino")
async def cartoon_menu(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("🎬 <b>Kino bo'limi</b>", reply_markup=cartoon_submenu())


# ======================================================================
# 🎬 ADD CARTOON
# ======================================================================
@router.message(F.text.in_({"🎬 Kino qo'shish", "🎬 Kino joylash"}))
async def add_cartoon_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(AddCartoon.type)
    await message.answer(
        "Kino turini tanlang:", reply_markup=cancel_keyboard()
    )
    await message.answer("👇", reply_markup=cartoon_type_keyboard())


@router.callback_query(AddCartoon.type, F.data.startswith("ctype:"))
async def add_cartoon_type(callback: CallbackQuery, state: FSMContext) -> None:
    _, ctype = callback.data.split(":")
    await state.update_data(is_serial=(ctype == "serial"))
    await state.set_state(AddCartoon.code)
    await callback.message.edit_text(f"✅ Tur: <b>{ctype}</b>")
    await callback.message.answer("🔑 Kino uchun <b>kod</b> kiriting (masalan: <code>001</code>):")
    await callback.answer()


@router.message(AddCartoon.code, TEXT_INPUT)
async def add_cartoon_code(message: Message, state: FSMContext) -> None:
    code = message.text.strip()
    if await queries.get_cartoon_by_code(code):
        await message.answer("❌ Bu kod band. Boshqa kod kiriting:")
        return
    await state.update_data(code=code)
    await state.set_state(AddCartoon.title)
    await message.answer("📝 Kino <b>nomini</b> kiriting:")


@router.message(AddCartoon.title, TEXT_INPUT)
async def add_cartoon_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=message.text.strip())
    await state.set_state(AddCartoon.description)
    await message.answer("🧾 Qisqa tavsif kiriting (yoki <code>-</code> bo'sh qoldirish uchun):")


@router.message(AddCartoon.description, TEXT_INPUT)
async def add_cartoon_description(message: Message, state: FSMContext) -> None:
    desc = "" if message.text.strip() == "-" else message.text.strip()
    await state.update_data(description=desc)
    data = await state.get_data()

    if data["is_serial"]:
        cartoon_id = await queries.add_cartoon(
            code=data["code"],
            title=data["title"],
            description=data["description"],
            is_serial=True,
            file_id=None,
            caption=None,
        )
        await state.clear()
        await message.answer(
            f"✅ Serial qo'shildi!\n\n"
            f"🔑 Kod: <code>{data['code']}</code>\n"
            f"🎬 Nom: <b>{data['title']}</b>\n\n"
            f"Endi <b>📺 Serialga qism qo'shish</b> tugmasi orqali qismlar yuklang.",
            reply_markup=admin_main_menu(),
        )
        return

    await state.set_state(AddCartoon.video)
    await message.answer("🎥 Endi kino <b>videosini</b> yuboring:")


@router.message(AddCartoon.video, F.video)
async def add_cartoon_video(message: Message, state: FSMContext) -> None:
    await state.update_data(file_id=message.video.file_id)
    await state.set_state(AddCartoon.caption)
    await message.answer("✍️ Video uchun caption kiriting (yoki <code>-</code> — avtomatik):")


@router.message(AddCartoon.caption, TEXT_INPUT)
async def add_cartoon_caption(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    caption = None if message.text.strip() == "-" else message.text.strip()
    await queries.add_cartoon(
        code=data["code"],
        title=data["title"],
        description=data["description"],
        is_serial=False,
        file_id=data["file_id"],
        caption=caption,
    )
    await state.clear()
    await message.answer(
        f"✅ Kino qo'shildi!\n\n"
        f"🔑 Kod: <code>{data['code']}</code>\n"
        f"🎬 Nom: <b>{data['title']}</b>",
        reply_markup=admin_main_menu(),
    )


# ======================================================================
# 📺 ADD EPISODE
# ======================================================================
@router.message(F.text == "📺 Serialga qism qo'shish")
async def add_episode_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(AddEpisode.cartoon_code)
    await message.answer("🔑 Serial <b>kodini</b> kiriting:", reply_markup=cancel_keyboard())


@router.message(AddEpisode.cartoon_code, TEXT_INPUT)
async def add_episode_code(message: Message, state: FSMContext) -> None:
    cartoon = await queries.get_cartoon_by_code(message.text.strip())
    if not cartoon:
        await message.answer("❌ Bunday kodli kino topilmadi. Qayta kiriting:")
        return
    if not cartoon["is_serial"]:
        await message.answer("❌ Bu kino serial emas. Oddiy kinoga qism qo'shib bo'lmaydi.")
        return
    await state.update_data(cartoon_id=cartoon["id"])
    await state.set_state(AddEpisode.video)
    next_n = await queries.next_episode_number(cartoon["id"])
    await message.answer(f"🎥 {next_n}-qism videosini yuboring:")


@router.message(AddEpisode.video, F.video)
async def add_episode_video(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    cartoon_id = data["cartoon_id"]
    n = await queries.next_episode_number(cartoon_id)
    caption = message.caption or f"📺 {n}-qism"
    await queries.add_episode(cartoon_id, n, message.video.file_id, caption)
    await message.answer(
        f"✅ {n}-qism qo'shildi!\n\n"
        "Yana qism qo'shish uchun video yuboring yoki <b>❌ Bekor qilish</b>.",
    )


# ======================================================================
# 🗑 DELETE CARTOON
# ======================================================================
@router.message(F.text == "🗑 Kinoni o'chirish")
async def delete_cartoon_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(DeleteCartoon.code)
    await message.answer(
        "🔑 O'chiriladigan kino <b>kodini</b> kiriting:", reply_markup=cancel_keyboard()
    )


@router.message(DeleteCartoon.code, TEXT_INPUT)
async def delete_cartoon_confirm(message: Message, state: FSMContext) -> None:
    cartoon = await queries.get_cartoon_by_code(message.text.strip())
    if not cartoon:
        await message.answer("❌ Topilmadi. Qayta kiriting yoki bekor qiling.")
        return
    await state.clear()
    await message.answer(
        f"Haqiqatan <b>{cartoon['title']}</b> (kod: <code>{cartoon['code']}</code>) o'chirilsinmi?",
        reply_markup=confirm_keyboard("delcartoon", cartoon["id"]),
    )


@router.callback_query(F.data.startswith("confirm:delcartoon:"))
async def delete_cartoon_do(callback: CallbackQuery) -> None:
    cid = int(callback.data.split(":")[2])
    await queries.delete_cartoon(cid)
    await callback.message.edit_text("🗑 O'chirildi.")
    await callback.answer()


# ======================================================================
# 🛠 EDIT CARTOON
# ======================================================================
@router.message(F.text == "🛠 Kinoni tahrirlash")
async def edit_cartoon_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(EditCartoon.code)
    await message.answer("🔑 Tahrirlash uchun kino <b>kodini</b> kiriting:", reply_markup=cancel_keyboard())


@router.message(EditCartoon.code, TEXT_INPUT)
async def edit_cartoon_pick(message: Message, state: FSMContext) -> None:
    cartoon = await queries.get_cartoon_by_code(message.text.strip())
    if not cartoon:
        await message.answer("❌ Topilmadi. Qayta kiriting.")
        return
    await state.update_data(cartoon_id=cartoon["id"])
    text = (
        f"🛠 Tahrirlash:\n\n"
        f"🔑 Kod: <code>{cartoon['code']}</code>\n"
        f"🎬 Nom: <b>{cartoon['title']}</b>\n"
        f"🧾 Tavsif: {cartoon['description'] or '-'}\n\n"
        f"Qaysi maydonni o'zgartirmoqchisiz?"
    )
    await message.answer(text, reply_markup=edit_cartoon_keyboard(cartoon["id"]))


@router.callback_query(F.data.startswith("edit:"))
async def edit_field_choose(callback: CallbackQuery, state: FSMContext) -> None:
    _, field, cid = callback.data.split(":")
    await state.set_state(EditCartoon.value)
    await state.update_data(cartoon_id=int(cid), field=field)
    prompts = {
        "title": "📝 Yangi nom kiriting:",
        "description": "🧾 Yangi tavsif kiriting:",
        "code": "🔑 Yangi kod kiriting:",
    }
    await callback.message.answer(prompts[field], reply_markup=cancel_keyboard())
    await callback.answer()


@router.message(EditCartoon.value, TEXT_INPUT)
async def edit_field_save(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    field = data["field"]
    cid = data["cartoon_id"]
    val = message.text.strip()

    if field == "code":
        existing = await queries.get_cartoon_by_code(val)
        if existing and existing["id"] != cid:
            await message.answer("❌ Bu kod band. Boshqa kod kiriting.")
            return

    await queries.update_cartoon(cid, **{field: val})
    await state.clear()
    await message.answer("✅ Saqlandi.", reply_markup=admin_main_menu())


# ======================================================================
# 👥 ADMINS SUBMENU
# ======================================================================
@router.message(F.text.in_({"👥 Adminlar", " Adminlar", "Adminlar"}))
async def admins_menu(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("👥 <b>Adminlar bo'limi</b>", reply_markup=admins_submenu())


@router.message(F.text.in_({"⬅️ Adminlar menyusi", "Adminlar menyusi"}))
async def back_to_admins_menu(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("👥 <b>Adminlar bo'limi</b>", reply_markup=admins_submenu())


@router.message(F.text.in_({"📋 Adminlar ro'yxati", "Adminlar ro'yxati"}))
async def list_admins(message: Message) -> None:
    if not await is_admin(message.from_user.id):
        return
    admins = await queries.list_admins()
    if not admins:
        await message.answer("Adminlar yo'q.", reply_markup=admins_submenu())
        return
    text = "👥 <b>Adminlar ro'yxati:</b>\n\n"
    for a in admins:
        mark = "👑" if a["id"] == config.SUPER_ADMIN_ID else "•"
        text += f"{mark} <b>{a['full_name']}</b> (ID: <code>{a['id']}</code>)\n"
    await message.answer(
        text, reply_markup=admins_list_keyboard(admins, config.SUPER_ADMIN_ID)
    )


@router.message(F.text.in_({"➕ Admin qo'shish", "Admin qo'shish"}))
async def add_admin_start(message: Message, state: FSMContext) -> None:
    if not await is_super_admin(message.from_user.id):
        await message.answer("❌ Bu amal faqat bosh admin uchun.")
        return
    await state.set_state(AddAdmin.user_id)
    await message.answer(
        "🆔 Yangi adminning Telegram ID raqamini kiriting:", reply_markup=cancel_keyboard()
    )


@router.message(AddAdmin.user_id, TEXT_INPUT)
async def add_admin_get_id(message: Message, state: FSMContext, bot: Bot) -> None:
    try:
        user_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ ID raqam bo'lishi kerak.")
        return
    username = None
    auto_name = f"ID {user_id}"
    try:
        chat = await bot.get_chat(user_id)
        username = chat.username
        auto_name = chat.full_name or auto_name
    except Exception:
        pass
    await state.update_data(user_id=user_id, username=username)
    await state.set_state(AddAdmin.name)
    await message.answer(
        f"✏️ Admin uchun <b>ism</b> kiriting:\n"
        f"(Telegram'dan topilgan: <code>{auto_name}</code> — shu bo'lsa tayyor yuboring)"
    )


@router.message(AddAdmin.name, TEXT_INPUT)
async def add_admin_save(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    full_name = message.text.strip()
    await queries.add_admin(data["user_id"], data.get("username"), full_name)
    invalidate_admin_cache()
    await state.clear()
    await message.answer(f"✅ <b>{full_name}</b> admin qilindi.", reply_markup=admins_submenu())


@router.callback_query(F.data.startswith("admin:del:"))
async def admin_delete(callback: CallbackQuery) -> None:
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("Faqat bosh admin!", show_alert=True)
        return
    aid = int(callback.data.split(":")[2])
    if aid == config.SUPER_ADMIN_ID:
        await callback.answer("Bosh adminni o'chirib bo'lmaydi", show_alert=True)
        return
    await queries.remove_admin(aid)
    invalidate_admin_cache()
    await callback.message.edit_text("🗑 Admin o'chirildi.")
    await callback.answer()


# ======================================================================
# 📊 STATISTICS
# ======================================================================
@router.message(F.text == "📊 Statistika")
async def stats(message: Message) -> None:
    if not await is_admin(message.from_user.id):
        return
    users = await queries.count_users()
    cartoons = await queries.count_cartoons()
    admins = await queries.list_admins()
    unread = await queries.count_unread_messages()
    subs = await queries.list_subscriptions()
    active_subs = sum(1 for s in subs if s["is_active"])

    await message.answer(
        "📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{users}</b>\n"
        f"🎬 Kinolar: <b>{cartoons}</b>\n"
        f"👑 Adminlar: <b>{len(admins)}</b>\n"
        f"📩 O'qilmagan murojaatlar: <b>{unread}</b>\n"
        f"📡 Obuna talablari: <b>{active_subs}</b> aktiv / {len(subs)} jami"
    )


# ======================================================================
# 📢 BROADCAST
# ======================================================================
@router.message(F.text == "📢 Reklama yuborish")
async def broadcast_start(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.set_state(Broadcast.message)
    await message.answer(
        "📢 Yubormoqchi bo'lgan <b>xabaringizni</b> (matn / rasm / video / har qanday) yuboring.\n"
        "U barcha foydalanuvchilarga yuboriladi.",
        reply_markup=cancel_keyboard(),
    )


@router.message(Broadcast.message, ~F.text.in_(NAV_BUTTONS))
async def broadcast_receive(message: Message, state: FSMContext) -> None:
    await state.update_data(chat_id=message.chat.id, message_id=message.message_id)
    await state.set_state(Broadcast.confirm)
    total = await queries.count_users()
    await message.answer(
        f"Ushbu xabar <b>{total}</b> foydalanuvchiga yuborilsinmi?",
        reply_markup=confirm_keyboard("broadcast", 0),
    )


@router.callback_query(F.data == "confirm:broadcast:0")
async def broadcast_do(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    await callback.message.edit_text("📤 Yuborilmoqda... kuting.")

    stats_res = await broadcaster.broadcast(
        bot, from_chat_id=data["chat_id"], message_id=data["message_id"]
    )

    await callback.message.answer(
        f"✅ <b>Yuborish yakunlandi</b>\n\n"
        f"Jami: <b>{stats_res['total']}</b>\n"
        f"✅ Yuborildi: <b>{stats_res['sent']}</b>\n"
        f"🚫 Bloklagan: <b>{stats_res['blocked']}</b>\n"
        f"❌ Xato: <b>{stats_res['failed']}</b>"
    )
    await callback.answer()


# ======================================================================
# 📩 MESSAGES / MUROJAATLAR
# ======================================================================
@router.message(F.text == "📩 Murojaatlar")
async def list_messages(message: Message) -> None:
    if not await is_admin(message.from_user.id):
        return
    msgs = await queries.list_messages(unread_only=True, limit=20)
    if not msgs:
        await message.answer("📭 O'qilmagan murojaatlar yo'q.")
        return
    await message.answer(f"📩 O'qilmagan: {len(msgs)}")
    for m in msgs:
        text = (
            f"👤 <b>{m['full_name'] or 'N/A'}</b> "
            f"(@{m['username'] or '-'}, ID: <code>{m['user_id']}</code>)\n"
            f"🕒 {m['created_at']}\n\n"
            f"💬 {m['text']}"
        )
        await message.answer(
            text, reply_markup=message_actions_keyboard(m["id"], m["user_id"])
        )


@router.callback_query(F.data.startswith("read:"))
async def mark_read(callback: CallbackQuery) -> None:
    mid = int(callback.data.split(":")[1])
    await queries.mark_message_read(mid)
    await callback.answer("✅ O'qildi deb belgilandi")
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


@router.callback_query(F.data.startswith("reply:"))
async def reply_start(callback: CallbackQuery, state: FSMContext) -> None:
    _, uid, mid = callback.data.split(":")
    await state.set_state(ReplyToUser.text)
    await state.update_data(user_id=int(uid), msg_id=int(mid))
    await callback.message.answer(
        f"✍️ <code>{uid}</code> uchun javob matnini kiriting:",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.message(ReplyToUser.text, TEXT_INPUT)
async def reply_send(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    await state.clear()
    try:
        await bot.send_message(
            data["user_id"], f"📩 <b>Admin javobi:</b>\n\n{message.text}"
        )
        await queries.mark_message_read(data["msg_id"])
        await message.answer("✅ Yuborildi.", reply_markup=admin_main_menu())
    except Exception as e:
        logger.exception("reply failed")
        await message.answer(f"❌ Yuborib bo'lmadi: {e}", reply_markup=admin_main_menu())


# ======================================================================
# 📡 CHANNELS / PLATFORMS (list/manage — same subs table)
# ======================================================================
@router.message(F.text.in_({"📡 Kanallar / Platformalar", "🔒 Majburiy obuna"}))
async def subs_menu(message: Message) -> None:
    if not await is_admin(message.from_user.id):
        return
    subs = await queries.list_subscriptions()
    text = "🔒 <b>Majburiy obuna platformalar</b>\n\n"
    if not subs:
        text += "Hech narsa qo'shilmagan."
    else:
        for s in subs:
            text += f"{s['subscription_level']}-daraja: <b>{s['title']}</b>\n"
    await message.answer(text, reply_markup=subscription_list_keyboard(subs))


@router.callback_query(F.data == "sub:list")
async def sub_back_to_list(callback: CallbackQuery) -> None:
    subs = await queries.list_subscriptions()
    text = "🔒 <b>Majburiy obuna platformalar</b>\n\n"
    if not subs:
        text += "Hech narsa qo'shilmagan."
    else:
        for s in subs:
            text += f"{s['subscription_level']}-daraja: <b>{s['title']}</b>\n"
    await callback.message.edit_text(text, reply_markup=subscription_list_keyboard(subs))
    await callback.answer()


@router.callback_query(F.data.startswith("sub:view:"))
async def sub_view(callback: CallbackQuery) -> None:
    sid = int(callback.data.split(":")[2])
    s = await queries.get_subscription(sid)
    if not s:
        await callback.answer("Topilmadi", show_alert=True)
        return
    status = "🟢 aktiv" if s["is_active"] else "🔴 o'chiq"
    icon = {"channel": "📢", "group": "👥", "instagram": "📸", "bot": "🤖", "url": "🔗"}[s["type"]]
    target_text = f"🎯 Maqsad: {s['target_count']} ta" if s["target_count"] else "🎯 Maqsad: Cheklov yo'q"
    text = (
        f"{icon} <b>{s['title']}</b>\n\n"
        f"Daraja: <b>{s['subscription_level']}</b>\n"
        f"{target_text}\n"
        f"Turi: <b>{s['type']}</b>\n"
        f"Havola: {s['link']}\n"
        f"Chat ID: <code>{s['chat_id'] or '-'}</code>\n"
        f"Holati: {status}"
    )
    await callback.message.edit_text(
        text, reply_markup=subscription_actions_keyboard(sid, s["is_active"], s["subscription_level"], s["target_count"])
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sub:toggle:"))
async def sub_toggle(callback: CallbackQuery) -> None:
    sid = int(callback.data.split(":")[2])
    await queries.toggle_subscription(sid)
    sub_service.invalidate_subs_cache()
    sub_service.invalidate_user_cache()
    await sub_view(callback)


@router.callback_query(F.data.startswith("sub:level:"))
async def sub_change_level(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    sid = int(parts[2])
    new_level = int(parts[3])
    await queries.update_subscription_level(sid, new_level)
    sub_service.invalidate_subs_cache()
    sub_service.invalidate_user_cache()
    await callback.answer(f"✅ {new_level}-darajaga o'tkazildi")
    await sub_view(callback)


@router.callback_query(F.data.startswith("sub:target:"))
async def sub_edit_target(callback: CallbackQuery, state: FSMContext) -> None:
    sid = int(callback.data.split(":")[2])
    await state.update_data(sub_id=sid)
    await state.set_state(AddSubscription.target_count)
    await callback.message.answer(
        "🎯 Yangi maqsad sonini kiriting (0 = cheklov yo'q):", reply_markup=cancel_keyboard()
    )
    await callback.answer()


@router.message(AddSubscription.target_count, TEXT_INPUT)
async def sub_handle_target_count(message: Message, state: FSMContext) -> None:
    raw = message.text.strip()
    try:
        target = int(raw)
        if target < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Musbat raqam yoki 0 kiriting:")
        return

    data = await state.get_data()
    target_val = target if target > 0 else None

    if "sub_id" in data:
        # Editing existing subscription target
        await queries.update_subscription_target(data["sub_id"], target_val)
    else:
        # Creating new subscription
        await queries.add_subscription(
            data["stype"],
            data["title"],
            data["link"],
            data.get("chat_id"),
            data.get("subscription_level", 1),
            target_val,
        )
    sub_service.invalidate_subs_cache()
    sub_service.invalidate_user_cache()
    await state.clear()
    target_text = f"Maqsad: {target_val} ta" if target_val else "Cheklov yo'q"
    await message.answer(f"✅ {target_text}", reply_markup=admin_main_menu())


@router.callback_query(F.data.startswith("sub:del:"))
async def sub_del(callback: CallbackQuery) -> None:
    sid = int(callback.data.split(":")[2])
    await queries.delete_subscription(sid)
    sub_service.invalidate_subs_cache()
    sub_service.invalidate_user_cache()
    await callback.answer("🗑 O'chirildi")
    await sub_back_to_list(callback)


@router.callback_query(F.data == "sub:new")
async def sub_new(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddSubscription.level)
    await callback.message.answer("Obuna darajasini tanlang:", reply_markup=subscription_level_keyboard())
    await callback.answer()


@router.callback_query(AddSubscription.level, F.data.startswith("slevel:"))
async def sub_new_level(callback: CallbackQuery, state: FSMContext) -> None:
    _, level = callback.data.split(":")
    await state.update_data(subscription_level=int(level))
    await state.set_state(AddSubscription.type)
    await callback.message.edit_text(f"✅ Daraja: <b>{level}</b>")
    await callback.message.answer("Platforma turini tanlang:", reply_markup=subscription_type_keyboard())
    await callback.answer()


@router.callback_query(AddSubscription.type, F.data.startswith("stype:"))
async def sub_new_type(callback: CallbackQuery, state: FSMContext) -> None:
    _, stype = callback.data.split(":")
    await state.update_data(stype=stype)
    await state.set_state(AddSubscription.title)
    await callback.message.edit_text(f"✅ Tur: {stype}")
    await callback.message.answer("📝 Nom (foydalanuvchiga ko'rinadigan) kiriting:")
    await callback.answer()


@router.message(AddSubscription.title, TEXT_INPUT)
async def sub_new_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=message.text.strip())
    await state.set_state(AddSubscription.link)
    data = await state.get_data()
    if data["stype"] == "instagram":
        await message.answer("🔗 Instagram havolasini kiriting (masalan: <code>https://instagram.com/username</code>):")
    else:
        await message.answer(
            "🔗 Havolani kiriting (<code>https://t.me/...</code> yoki <code>@username</code>):\n"
            "💡 Zapros (so'rov) yoki maxfiy havola ham qo'llaniladi — Chat ID so'raladi."
        )


@router.message(AddSubscription.link, TEXT_INPUT)
async def sub_new_link(message: Message, state: FSMContext, bot: Bot) -> None:
    raw = message.text.strip()
    data = await state.get_data()
    stype = data["stype"]

    chat_id = None
    link = raw

    if stype in ("channel", "group"):
        # Derive @username and try to resolve chat_id for getChatMember
        username = None
        if raw.startswith("@"):
            username = raw
            link = f"https://t.me/{raw[1:]}"
        elif "t.me/" in raw:
            uname = raw.split("t.me/")[-1].strip("/").split("?")[0]
            if uname and not uname.startswith("+"):
                username = "@" + uname
        # Try to resolve chat_id (bot must be admin in channel/group)
        if username:
            try:
                chat = await bot.get_chat(username)
                chat_id = str(chat.id)
            except Exception as e:
                logger.warning("Cannot resolve %s: %s", username, e)
                await message.answer(
                    "⚠️ Diqqat: kanal/guruhni avto-tekshirish uchun bot u yerda <b>admin</b> bo'lishi kerak.\n"
                    "Hozircha saqlayman, keyinchalik botni admin qilganingizdan so'ng ishlaydi."
                )
                chat_id = username
        else:
            # Private invite link or request link (+hash) — ask for numeric chat_id
            await state.update_data(link=link)
            await state.set_state(AddSubscription.chat_id)
            await message.answer(
                "🔒 Maxfiy / zapros havola aniqlandi.\n\n"
                "Obunani tekshirish uchun kanalning <b>raqamli Chat ID</b>sini kiriting.\n"
                "Uni bilish uchun kanalga <b>@getmyid_bot</b> yoki <b>@userinfobot</b> qo'shing.\n\n"
                "Masalan: <code>-1001234567890</code>"
            )
            return

    await state.update_data(link=link, chat_id=chat_id)
    await state.set_state(AddSubscription.target_count)
    await message.answer(
        "🎯 Nechta odam o'tgandan keyin avtomatik o'chirishni xohlaysiz?\n"
        "(Misol: 1000 - 1000 ta odam o'tganda o'chiradi)\n"
        "Agar cheklov qo'ymoqchi bo'lmasangiz, <code>0</code> yuboring:",
    )


@router.message(AddSubscription.chat_id, TEXT_INPUT)
async def sub_new_chat_id(message: Message, state: FSMContext) -> None:
    raw = message.text.strip()
    data = await state.get_data()

    if not raw.lstrip("-").isdigit():
        await message.answer(
            "❌ Chat ID raqam bo'lishi kerak (masalan: <code>-1001234567890</code>). Qayta kiriting:"
        )
        return

    await state.update_data(chat_id=raw)
    await state.set_state(AddSubscription.target_count)
    await message.answer(
        "🎯 Nechta odam o'tgandan keyin avtomatik o'chirishni xohlaysiz?\n"
        "(Misol: 1000 - 1000 ta odam o'tganda o'chiradi)\n"
        "Agar cheklov qo'ymoqchi bo'lmasangiz, <code>0</code> yuboring:",
    )
    return




# ======================================================================
# 📢 POST TO CHANNEL
# ======================================================================
@router.message(F.text == "📢 Kanalga joylash")
async def post_channel_menu(message: Message, state: FSMContext) -> None:
    if not await is_admin(message.from_user.id):
        return
    await state.clear()
    channels = await queries.list_post_channels()
    text = "📢 <b>Kanalga joylash</b>\n\n"
    if channels:
        for ch in channels:
            text += f"📢 {ch['title']} — <code>{ch['chat_id']}</code>\n"
    else:
        text += "Hech qanday kanal qo'shilmagan."
    await message.answer(text, reply_markup=post_channels_keyboard(channels))


@router.callback_query(F.data == "pch:list")
async def post_channel_list(callback: CallbackQuery) -> None:
    channels = await queries.list_post_channels()
    text = "📢 <b>Kanalga joylash</b>\n\n"
    if channels:
        for ch in channels:
            text += f"📢 {ch['title']} — <code>{ch['chat_id']}</code>\n"
    else:
        text += "Hech qanday kanal qo'shilmagan."
    await callback.message.edit_text(text, reply_markup=post_channels_keyboard(channels))
    await callback.answer()


@router.callback_query(F.data == "pch:back")
async def post_channel_back(callback: CallbackQuery) -> None:
    await callback.message.delete()
    await callback.message.answer("🏠 Bosh menyu", reply_markup=admin_main_menu())
    await callback.answer()


@router.callback_query(F.data == "pch:add")
async def post_channel_add(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddPostChannel.channel_input)
    await callback.message.answer(
        "📢 Kanal <b>@username</b> yoki <b>chat ID</b>sini yuboring:\n"
        "(masalan: <code>@my_channel</code> yoki <code>-1001234567890</code>)",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.message(AddPostChannel.channel_input, TEXT_INPUT)
async def post_channel_save(message: Message, state: FSMContext, bot: Bot) -> None:
    raw = message.text.strip()
    try:
        chat = await bot.get_chat(raw)
        title = chat.title or raw
        chat_id = str(chat.id)
    except Exception:
        await message.answer(
            "❌ Kanal topilmadi. Bot kanalda <b>admin</b> bo'lishi kerak.\n"
            "Qayta kiriting yoki bekor qiling:"
        )
        return
    try:
        await queries.add_post_channel(title, chat_id)
    except Exception:
        await message.answer("❌ Bu kanal allaqachon qo'shilgan.")
        await state.clear()
        return
    await state.clear()
    await message.answer(
        f"✅ Kanal qo'shildi: <b>{title}</b>\nChat ID: <code>{chat_id}</code>",
        reply_markup=admin_main_menu(),
    )


@router.callback_query(F.data.startswith("pch:view:"))
async def post_channel_view(callback: CallbackQuery) -> None:
    cid = int(callback.data.split(":")[2])
    ch = await queries.get_post_channel(cid)
    if not ch:
        await callback.answer("Topilmadi", show_alert=True)
        return
    text = f"📢 <b>{ch['title']}</b>\n\nChat ID: <code>{ch['chat_id']}</code>"
    await callback.message.edit_text(text, reply_markup=post_channel_actions_keyboard(cid))
    await callback.answer()


@router.callback_query(F.data.startswith("pch:del:"))
async def post_channel_delete(callback: CallbackQuery) -> None:
    cid = int(callback.data.split(":")[2])
    await queries.delete_post_channel(cid)
    await callback.answer("🗑 O'chirildi")
    # Refresh list
    channels = await queries.list_post_channels()
    text = "📢 <b>Kanalga joylash</b>\n\n"
    if channels:
        for ch in channels:
            text += f"📢 {ch['title']} — <code>{ch['chat_id']}</code>\n"
    else:
        text += "Hech qanday kanal qo'shilmagan."
    await callback.message.edit_text(text, reply_markup=post_channels_keyboard(channels))


@router.callback_query(F.data.startswith("pch:post:"))
async def post_channel_start_post(callback: CallbackQuery, state: FSMContext) -> None:
    cid = int(callback.data.split(":")[2])
    ch = await queries.get_post_channel(cid)
    if not ch:
        await callback.answer("Topilmadi", show_alert=True)
        return
    await state.update_data(post_channel_id=cid, post_channel_chat_id=ch["chat_id"], post_channel_title=ch["title"])
    await state.set_state(PostToChannel.code)
    await callback.message.answer(
        f"📢 Kanal: <b>{ch['title']}</b>\n\n"
        "🔑 Kino <b>kodini</b> kiriting:",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.message(PostToChannel.code, TEXT_INPUT)
async def post_to_channel_code(message: Message, state: FSMContext) -> None:
    code = message.text.strip()
    cartoon = await queries.get_cartoon_by_code(code)
    if not cartoon:
        await message.answer("❌ Bunday kodli kino topilmadi. Qayta kiriting:")
        return
    await state.update_data(cartoon_code=code, cartoon_title=cartoon["title"])
    await state.set_state(PostToChannel.button_text)
    await message.answer(
        f"✅ Kino: <b>{cartoon['title']}</b> (kod: <code>{code}</code>)\n\n"
        f"✍️ Tugma uchun <b>yozuv</b>ni kiriting:\n"
        f"(masalan: <code>Tomosha qilish ✅</code> yoki <code>🎬 Ko'rish</code>)\n\n"
        f"Standart uchun <code>-</code> yuboring.",
    )


@router.message(PostToChannel.button_text, TEXT_INPUT)
async def post_to_channel_button_text(message: Message, state: FSMContext) -> None:
    raw = message.text.strip()
    btn_text = "Tomosha qilish ✅" if raw == "-" else raw
    await state.update_data(button_text=btn_text)
    await state.set_state(PostToChannel.content)
    await message.answer(
        f"✅ Tugma: <b>{btn_text}</b>\n\n"
        f"📸 Endi kanalga joylanadigan <b>postni</b> yuboring:\n"
        f"(Rasm, video yoki matn — xohlagan formatda)",
    )


@router.message(PostToChannel.content, ~F.text.in_(NAV_BUTTONS))
async def post_to_channel_content(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    channel = data["post_channel_chat_id"]
    cartoon_code = data["cartoon_code"]
    cartoon_title = data["cartoon_title"]
    btn_text = data.get("button_text", "Tomosha qilish ✅")

    me = await bot.get_me()
    kb = watch_button_keyboard(me.username, cartoon_code, btn_text)

    try:
        await bot.copy_message(
            chat_id=channel,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            reply_markup=kb,
        )
        await state.clear()
        await message.answer(
            f"✅ <b>{cartoon_title}</b> kanalga muvaffaqiyatli joylandi!\n"
            f"📢 Kanal: <b>{data['post_channel_title']}</b>",
            reply_markup=admin_main_menu(),
        )
    except Exception as e:
        logger.exception("Channel post failed")
        await message.answer(
            f"❌ Kanalga yuborib bo'lmadi:\n<code>{e}</code>\n\n"
            f"Bot kanalda <b>admin</b> ekanligini tekshiring.",
        )


# ---- Miscellaneous cancel callback ----
@router.callback_query(F.data == "cancel")
async def cancel_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer("❌ Bekor qilindi")


@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery) -> None:
    await callback.answer()


# ---- /admin command shortcut ----
@router.message(Command("admin"))
async def admin_cmd(message: Message) -> None:
    if not await is_admin(message.from_user.id):
        return
    await message.answer("👑 Admin panel", reply_markup=admin_main_menu())
