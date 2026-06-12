import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    SUPER_ADMIN_ID: int = int(os.getenv("SUPER_ADMIN_ID", "0"))
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "database/bot.db")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    SECONDARY_SUBSCRIPTION_AFTER_CODES: int = int(
        os.getenv("SECONDARY_SUBSCRIPTION_AFTER_CODES", "3")
    )

    @classmethod
    def validate(cls) -> None:
        if not cls.BOT_TOKEN:
            raise RuntimeError("BOT_TOKEN is not set in .env")
        if not cls.SUPER_ADMIN_ID:
            raise RuntimeError("SUPER_ADMIN_ID is not set in .env")


config = Config()
