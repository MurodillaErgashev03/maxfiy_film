import logging

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, ChatJoinRequest

from keyboards.user import subscription_keyboard, user_main_menu
from services import subscription as sub_service
from services.auth import is_admin

router = Router(name="subscription-gate")
logger = logging.getLogger(__name__)


@router.chat_join_request()
async def remember_subscription_join_request(request: ChatJoinRequest) -> None:
    recorded = await sub_service.record_join_request_if_required(
        chat_id=request.chat.id,
        user_id=request.from_user.id,
    )
    if recorded:
        logger.info(
            "Recorded subscription join request: user=%s chat=%s",
            request.from_user.id,
            request.chat.id,
        )


@router.callback_query(F.data.startswith("check_subs"))
async def check_subs(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "check_subs:1").split(":")
    subscription_level = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1

    # Force a fresh check by invalidating any stale cache entry first.
    sub_service.invalidate_user_cache(callback.from_user.id)

    missing = await sub_service.get_unsubscribed(
        bot, callback.from_user.id, subscription_level=subscription_level
    )
    tg_missing = [m for m in missing if m["type"] in ("channel", "group")]

    if tg_missing:
        await callback.answer("Hali barcha kanallarga obuna bo'lmagansiz!", show_alert=True)
        try:
            await callback.message.edit_reply_markup(
                reply_markup=subscription_keyboard(missing, subscription_level)
            )
        except Exception:
            # Message might be unchanged - ignore.
            pass
        return

    await callback.answer("Tasdiqlandi!")
    try:
        await callback.message.delete()
    except Exception:
        pass

    if subscription_level == 2:
        greet = "Tasdiqlandi! Endi kino kodini qayta yuborishingiz mumkin."
    else:
        greet = (
            "Xush kelibsiz, admin!"
            if await is_admin(callback.from_user.id)
            else "Xush kelibsiz! Kino kodini yuboring yoki menyudan foydalaning."
        )
    await callback.message.answer(greet, reply_markup=user_main_menu())
