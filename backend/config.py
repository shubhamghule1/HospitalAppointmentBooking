from pydantic import PositiveInt, PostgresDsn
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: PostgresDsn | None = None
    slot_hold_seconds: PositiveInt = 300
    hold_cleanup_interval_seconds: PositiveInt = 30
