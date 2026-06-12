import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)

from database import queries

logger = logging.getLogger(__name__)

# Telegram allows ~30 msg/s globally to different users. We run 25 concurrent
# send tasks to stay a hair under the limit; the per-chat limit (1 msg/s)
# doesn't apply here because each task targets a different chat.
CONCURRENCY = 25
QUEUE_MAX = 2000


async def broadcast(bot: Bot, from_chat_id: int, message_id: int) -> dict:
    """Fan-out without spawning one asyncio.Task per user (OOM-safe at ~1M users).

    No locks needed: asyncio is single-threaded, and counter increments
    (sent += 1) have no yield point, so they are atomic between awaits.
    Concurrency is bounded by the fixed worker count (CONCURRENCY).
    """
    queue: asyncio.Queue[int | None] = asyncio.Queue(maxsize=QUEUE_MAX)
    sent = failed = blocked = 0
    total = 0

    async def send_one(uid: int) -> None:
        nonlocal sent, failed, blocked
        for attempt in range(3):
            try:
                await bot.copy_message(
                    chat_id=uid,
                    from_chat_id=from_chat_id,
                    message_id=message_id,
                    disable_notification=True,
                )
                sent += 1
                return
            except TelegramForbiddenError:
                blocked += 1
                await queries.mark_blocked(uid)
                return
            except TelegramRetryAfter as e:
                logger.warning("Flood limit; sleeping %ss", e.retry_after)
                await asyncio.sleep(e.retry_after + 0.5)
                continue
            except TelegramNetworkError:
                await asyncio.sleep(1 + attempt)
                continue
            except TelegramBadRequest:
                failed += 1
                return
            except Exception:
                logger.exception("Broadcast unexpected error for user %s", uid)
                failed += 1
                return
        failed += 1

    async def producer() -> None:
        nonlocal total
        async for uid in queries.iter_active_user_ids():
            total += 1
            await queue.put(uid)
        for _ in range(CONCURRENCY):
            await queue.put(None)

    async def worker() -> None:
        while True:
            uid = await queue.get()
            try:
                if uid is None:
                    return
                await send_one(uid)
            finally:
                queue.task_done()

    prod = asyncio.create_task(producer())
    workers = [asyncio.create_task(worker()) for _ in range(CONCURRENCY)]
    await prod
    await asyncio.gather(*workers)

    logger.info(
        "Broadcast finished: total=%s sent=%s blocked=%s failed=%s",
        total,
        sent,
        blocked,
        failed,
    )
    return {"sent": sent, "failed": failed, "blocked": blocked, "total": total}
