from sqlalchemy import URL, make_url

from backend.config import Settings


def database_url(settings: Settings | None = None) -> URL:
    """Build a SQLAlchemy URL, defaulting PostgreSQL connections to psycopg."""
    configured_url = (settings if settings is not None else Settings()).database_url
    if configured_url is None:
        raise RuntimeError("Set DATABASE_URL before running a database command")
    url = make_url(str(configured_url))
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg")
    return url
