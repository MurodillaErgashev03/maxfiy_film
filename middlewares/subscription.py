import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot
from aiogram.types import CallbackQuery, Message, TelegramObject

from keyboards.user import subscription_keyboard
from services import subscription as sub_service
from services.auth import is_admin

logger = logging.getLogger(__name__)

# These are the *only* commands/callbacks that must work even when the user
# isn't subscribed yet — otherwise they'd be stuck on the gate screen forever.
GATE_BYPASS_COMMANDS = {"/start"}
GATE_BYPASS_CALLBACKS = {"check_subs"}


class SubscriptionMiddleware(BaseMiddleware):
    """Blocks user updates until all Telegram-side mandatory subs are satisfied.

    Runs at the outer level so we never reach a handler for a non-subscribed
    user. Admins bypass entirely. Cached — see services/subscription.py.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        bot: Bot = data["bot"]
        user_id: int | None = None
        bypass = False

        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
            if event.text and event.text.split()[0] in GATE_BYPASS_COMMANDS:
                bypass = True
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None
            if event.data and event.data.split(":")[0] in GATE_BYPASS_CALLBACKS:
                bypass = True
        else:
            return await handler(event, data)

        if user_id is None:
            return await handler(event, data)

        if bypass or await is_admin(user_id):
            return await handler(event, data)

        if await sub_service.is_user_subscribed(bot, user_id, subscription_level=1):
            return await handler(event, data)

        # Not subscribed — show the gate and swallow the update.
        missing = await sub_service.get_unsubscribed(bot, user_id, subscription_level=1)
        text = (
            "📌 <b>Iltimos quyidagi sahifalarga obuna bo'ling:</b>\n\n"
            "Obuna bo'lgach <b>✅ Tekshirish</b> tugmasini bosing."
        )
        try:
            if isinstance(event, Message):
                await event.answer(text, reply_markup=subscription_keyboard(missing, 1))
            else:  # CallbackQuery
                await event.answer("Iltimos obuna bo'ling", show_alert=True)
                await event.message.answer(text, reply_markup=subscription_keyboard(missing, 1))
        except Exception:
            logger.exception("Failed to deliver subscription prompt")
        return None
