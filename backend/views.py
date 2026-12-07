from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from backend.models import BookingStatus
from backend.services.payment_gateway import MockPaymentToken


class AvailableSlotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider_id: str
    starts_at: datetime
    ends_at: datetime


class HoldResponse(BaseModel):
    booking_id: UUID
    slot_id: UUID
    status: Literal["HELD"] = "HELD"
    hold_expires_at: datetime


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    booking_id: UUID
    slot_id: UUID
    status: BookingStatus
    hold_expires_at: datetime | None


class MockPaymentRequest(BaseModel):
    payment_token: MockPaymentToken
