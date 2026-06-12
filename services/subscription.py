import asyncio
import logging
import time

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError

from database import queries

logger = logging.getLogger(__name__)

ALLOWED_MEMBER_STATUSES = {"creator", "administrator", "member", "restricted"}

# Per-user "is fully subscribed" cache — keeps Telegram API calls bounded
# when the same user sends many messages in a row (search spam, button mashing).
_CACHE_TTL_SEC = 60
_USER_CACHE_MAX_ENTRIES = 200_000
_user_pass_cache: dict[tuple[int, int], float] = {}


def _trim_user_pass_cache() -> None:
    if len(_user_pass_cache) <= _USER_CACHE_MAX_ENTRIES:
        return
    now = time.monotonic()
    stale = [k for k, exp in list(_user_pass_cache.items()) if exp <= now]
    for k in stale:
        _user_pass_cache.pop(k, None)
    if len(_user_pass_cache) <= _USER_CACHE_MAX_ENTRIES:
        return
    sorted_keys = sorted(_user_pass_cache.keys(), key=lambda k: _user_pass_cache[k])
    drop_n = max(len(sorted_keys) // 4, 1)
    for k in sorted_keys[:drop_n]:
        _user_pass_cache.pop(k, None)

# Active-subscriptions list cache — admin changes are rare, so a short
# list-level cache saves one SELECT per incoming message.
_SUBS_CACHE_TTL_SEC = 10
_subs_cache: dict[str, object] = {"expires_at": 0.0, "items": []}
_subs_cache_lock = asyncio.Lock()


def invalidate_user_cache(user_id: int | None = None) -> None:
    if user_id is None:
        _user_pass_cache.clear()
    else:
        # O(1) — subscription_level is always 1 or 2
        _user_pass_cache.pop((user_id, 1), None)
        _user_pass_cache.pop((user_id, 2), None)


def invalidate_subs_cache() -> None:
    _subs_cache["expires_at"] = 0.0


async def _get_active_subs() -> list:
    async with _subs_cache_lock:
        now = time.monotonic()
        if now < _subs_cache["expires_at"]:
            return _subs_cache["items"]  # type: ignore[return-value]
        items = await queries.list_subscriptions(only_active=True)
        _subs_cache["items"] = items
        _subs_cache["expires_at"] = now + _SUBS_CACHE_TTL_SEC
        return items


async def _get_active_subs_for_level(subscription_level: int) -> list:
    subs = await _get_active_subs()
    return [
        sub
        for sub in subs
        if int(sub["subscription_level"] if "subscription_level" in sub.keys() else 1)
        == subscription_level
    ]


async def _check_telegram_membership(bot: Bot, chat_id: str, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        return member.status in ALLOWED_MEMBER_STATUSES
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        logger.warning("get_chat_member failed for %s in %s: %s", user_id, chat_id, e)
        return False
    except TelegramNetworkError:
        # Transient — don't flip the gate on a momentary hiccup
        logger.warning("Network error checking membership for %s in %s", user_id, chat_id)
        return True
    except Exception:
        logger.exception("Unexpected error checking membership")
        return False


async def record_join_request_if_required(chat_id: int | str, user_id: int) -> bool:
    """Remember pending join requests for configured Telegram subscriptions."""
    chat_id_str = str(chat_id)
    subs = await _get_active_subs()
    for sub in subs:
        if sub["type"] in ("channel", "group") and str(sub["chat_id"]) == chat_id_str:
            await queries.add_subscription_join_request(chat_id_str, user_id)
            invalidate_user_cache(user_id)
            logger.info("Recorded join request for %s in %s", user_id, chat_id_str)

            # Check if target count reached and deactivate if so
            if await queries.check_and_deactivate_subscription_if_target_reached(sub["id"]):
                invalidate_subs_cache()
                logger.info("Subscription %s (%s) deactivated: target reached", sub["id"], sub["title"])

            return True
    return False


async def _has_pending_join_request(chat_id: str, user_id: int) -> bool:
    return await queries.has_subscription_join_request(str(chat_id), user_id)


async def get_unsubscribed(bot: Bot, user_id: int, subscription_level: int = 1) -> list:
    """Return active subscriptions the user hasn't joined.

    Instagram/bot/url entries are always surfaced (can't verify server-side).
    Telegram checks run concurrently via asyncio.gather for speed.
    """
    subs = await _get_active_subs_for_level(subscription_level)
    missing = []
    tg_checks = []  # (sub, chat_id) for concurrent membership checks

    for sub in subs:
        if sub["type"] in ("channel", "group"):
            chat_id = sub["chat_id"]
            if not chat_id:
                missing.append(sub)
            else:
                tg_checks.append((sub, chat_id))
        elif sub["type"] in ("instagram", "bot", "url"):
            missing.append(sub)

    if tg_checks:
        results = await asyncio.gather(
            *(_check_telegram_membership(bot, cid, user_id) for _, cid in tg_checks)
        )
        for (sub, _), is_member in zip(tg_checks, results):
            if not is_member:
                missing.append(sub)

    return missing


async def is_user_subscribed(bot: Bot, user_id: int, subscription_level: int = 1) -> bool:
    """Cached fast path. Checks only the verifiable (Telegram) subscriptions.

    All channel/group checks run concurrently via asyncio.gather.
    """
    now = time.monotonic()
    cache_key = (user_id, subscription_level)
    expiry = _user_pass_cache.get(cache_key, 0.0)
    if now < expiry:
        return True

    subs = await _get_active_subs_for_level(subscription_level)
    chat_ids = [
        sub["chat_id"]
        for sub in subs
        if sub["type"] in ("channel", "group") and sub["chat_id"]
    ]

    if chat_ids:
        results = await asyncio.gather(
            *(_check_telegram_membership(bot, cid, user_id) for cid in chat_ids)
        )
        if not all(results):
            _user_pass_cache.pop(cache_key, None)
            return False

    _trim_user_pass_cache()
    _user_pass_cache[cache_key] = now + _CACHE_TTL_SEC
    return True
