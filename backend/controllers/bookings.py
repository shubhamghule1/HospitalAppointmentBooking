from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.dependencies import get_patient_id, get_session
from backend.services.bookings import BookingNotFound, HoldExpired, lookup_booking, pay_for_booking
from backend.services.payment_gateway import PaymentGateway, get_payment_gateway
from backend.views import BookingResponse, MockPaymentRequest

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("/{booking_id}", responses={404: {"description": "Booking not found"}})
def get_booking(
    booking_id: UUID,
    session: Annotated[Session, Depends(get_session)],
    patient_id: Annotated[str, Depends(get_patient_id)],
) -> BookingResponse:
    # Return the current patient's booking state, including any hold deadline.
    try:
        state = lookup_booking(session, booking_id, patient_id)
    except BookingNotFound as error:
        raise HTTPException(status_code=404, detail="Booking not found") from error
    return BookingResponse.model_validate(state)


@router.post(
    "/{booking_id}/payment",
    responses={404: {"description": "Booking not found"}, 409: {"description": "Hold expired"}},
)
def pay_booking(
    booking_id: UUID,
    payment: MockPaymentRequest,
    session: Annotated[Session, Depends(get_session)],
    patient_id: Annotated[str, Depends(get_patient_id)],
    gateway: Annotated[PaymentGateway, Depends(get_payment_gateway)],
) -> BookingResponse:
    # Submit mock payment for the hold and return the resulting booking state.
    try:
        state = pay_for_booking(session, booking_id, patient_id, gateway, payment.payment_token)
    except BookingNotFound as error:
        raise HTTPException(status_code=404, detail="Booking not found") from error
    except HoldExpired as error:
        raise HTTPException(status_code=409, detail="Booking hold has expired") from error
    return BookingResponse.model_validate(state)
