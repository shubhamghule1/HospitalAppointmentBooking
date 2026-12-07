from collections.abc import Iterator
from typing import cast

from fastapi import HTTPException, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from backend.config import Settings


def get_patient_id() -> str:
    return "demo-patient"


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_session(request: Request) -> Iterator[Session]:
    engine = cast(Engine | None, request.app.state.engine)
    if engine is None:
        raise HTTPException(status_code=503, detail="Database is not configured")
    with Session(engine) as session:
        yield session
