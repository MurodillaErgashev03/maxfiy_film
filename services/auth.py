import time

from config import config
from database import queries

_ADMIN_CACHE_POS_TTL = 120.0
_ADMIN_CACHE_NEG_TTL = 30.0
_ADMIN_CACHE_MAX = 50_000
_admin_ok_until: dict[int, float] = {}


def invalidate_admin_cache() -> None:
    """Call after admins table changes."""
    _admin_ok_until.clear()


async def is_admin(user_id: int) -> bool:
    if user_id == config.SUPER_ADMIN_ID:
        return True
    now = time.monotonic()
    until = _admin_ok_until.get(user_id)
    if until is not None and now < until:
        return True
    neg_until = _admin_ok_until.get(-user_id)
    if neg_until is not None and now < neg_until:
        return False

    ok = await queries.is_admin(user_id)

    if len(_admin_ok_until) >= _ADMIN_CACHE_MAX:
        _admin_ok_until.clear()
    if ok:
        _admin_ok_until.pop(-user_id, None)
        _admin_ok_until[user_id] = now + _ADMIN_CACHE_POS_TTL
    else:
        _admin_ok_until.pop(user_id, None)
        _admin_ok_until[-user_id] = now + _ADMIN_CACHE_NEG_TTL
    return ok


async def is_super_admin(user_id: int) -> bool:
    return user_id == config.SUPER_ADMIN_ID


async def ensure_super_admin_registered() -> None:
    if not config.SUPER_ADMIN_ID:
        return
    await queries.add_admin(config.SUPER_ADMIN_ID, None, "Super Admin")
