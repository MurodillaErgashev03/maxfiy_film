import asyncio
import logging
import sys

# Windows console: force UTF-8 so emojis in logs don't crash the process.
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import config
from database.db import db
from handlers import build_root_router
from middlewares.subscription import SubscriptionMiddleware
from services.auth import ensure_super_admin_registered


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    # aiogram's per-request chatter at INFO is noisy — tame it
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)


async def main() -> None:
    setup_logging()
    config.validate()

    await db.init()
    await ensure_super_admin_registered()

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    gate = SubscriptionMiddleware()
    dp.message.outer_middleware(gate)
    dp.callback_query.outer_middleware(gate)

    dp.include_router(build_root_router())

    me = await bot.get_me()
    logging.info("Bot @%s (id=%s) started", me.username, me.id)

    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Bot stopped")
