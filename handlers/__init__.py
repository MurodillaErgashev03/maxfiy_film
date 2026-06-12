from aiogram import Router

from . import user as user_mod
from . import admin as admin_mod
from . import subscription as sub_mod


def build_root_router() -> Router:
    root = Router()
    # Subscription gate first
    root.include_router(sub_mod.router)
    root.include_router(admin_mod.router)
    root.include_router(user_mod.router)
    return root
