from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.dependencies import get_patient_id, get_session, get_settings
from backend.services.slots import SlotNotFound, SlotUnavailable, create_hold, list_available_slots
from backend.views import AvailableSlotResponse, HoldResponse

router = APIRouter(prefix="/slots", tags=["slots"])


@router.get("")
def available_slots(
    session: Annotated[Session, Depends(get_session)],
    day: Annotated[date | None, Query(alias="date")] = None,
    provider_id: Annotated[str | None, Query(min_length=1)] = None,
) -> list[AvailableSlotResponse]:
    # List available appointments with optional clinic date and provider filters.
    return [
        AvailableSlotResponse.model_validate(slot)
        for slot in list_available_slots(session, day, provider_id)
    ]


@router.post(
    "/{slot_id}/bookings",
    status_code=status.HTTP_201_CREATED,
    responses={404: {"description": "Slot not found"}, 409: {"description": "Slot unavailable"}},
)
def hold_slot(
    slot_id: UUID,
    session: Annotated[Session, Depends(get_session)],
    patient_id: Annotated[str, Depends(get_patient_id)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HoldResponse:
    # Start a hold for the current patient and return its deadline.
    try:
        booking_id, deadline = create_hold(session, slot_id, patient_id, settings.slot_hold_seconds)
    except SlotNotFound as error:
        raise HTTPException(status_code=404, detail="Slot not found") from error
    except SlotUnavailable as error:
        raise HTTPException(status_code=409, detail="Slot is no longer available") from error
    return HoldResponse(booking_id=booking_id, slot_id=slot_id, hold_expires_at=deadline)
