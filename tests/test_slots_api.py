import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select, update
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.dependencies import get_patient_id
from backend.main import create_app
from backend.models import Booking, BookingStatus, PaymentAttempt, Slot, SlotStatus


@pytest.fixture
def slot_data() -> Iterator[tuple[Settings, UUID, str, datetime]]:
    """Create an isolated future slot and remove it and its bookings after the test."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("Set TEST_DATABASE_URL to a migrated PostgreSQL test database")
    settings = Settings.model_validate({"database_url": url, "slot_hold_seconds": 45})
    engine = create_engine(url)
    slot_id = uuid4()
    provider = f"test-{slot_id}"
    with Session(engine) as session, session.begin():
        now: datetime = session.execute(select(func.clock_timestamp())).scalar_one()
        starts = now + timedelta(days=1)
        session.add(Slot(id=slot_id, provider_id=provider, starts_at=starts,
                         ends_at=starts + timedelta(minutes=30)))
    try:
        yield settings, slot_id, provider, starts
    finally:
        with Session(engine) as session, session.begin():
            session.execute(update(Slot).where(Slot.id == slot_id).values(
                status=SlotStatus.OPEN, current_booking_id=None, hold_expires_at=None
            ))
            session.execute(delete(PaymentAttempt).where(PaymentAttempt.booking_id.in_(
                select(Booking.id).where(Booking.slot_id == slot_id)
            )))
            session.execute(delete(Booking).where(Booking.slot_id == slot_id))
            session.execute(delete(Slot).where(Slot.id == slot_id))
        engine.dispose()


def test_lists_and_holds_slot(slot_data: tuple[Settings, UUID, str, datetime]) -> None:
    """Exercise availability filters, hold creation, and repeat claim rejection."""
    settings, slot_id, provider, starts = slot_data
    with TestClient(create_app(settings)) as client:
        assert client.get("/slots", params={"provider_id": provider}).json()[0]["id"] == str(slot_id)
        assert client.get("/slots", params={"provider_id": "unknown"}).json() == []
        clinic_day = starts.astimezone(ZoneInfo("Asia/Kolkata")).date()
        assert client.get("/slots", params={
            "provider_id": provider, "date": clinic_day.isoformat()
        }).json()[0]["id"] == str(slot_id)
        assert client.get("/slots", params={"date": "bad"}).status_code == 422
        assert client.get("/slots", params={
            "provider_id": provider, "date": (starts.date() + timedelta(days=2)).isoformat()
        }).json() == []
        assert client.post(f"/slots/{uuid4()}/bookings").status_code == 404
        response = client.post(f"/slots/{slot_id}/bookings")
        assert response.status_code == 201
        hold = response.json()
        assert hold["slot_id"] == str(slot_id)
        assert hold["status"] == "HELD"
        expiry = datetime.fromisoformat(hold["hold_expires_at"])
        assert 0 < (expiry - datetime.now(expiry.tzinfo)).total_seconds() <= 45
        assert client.get("/slots", params={"provider_id": provider}).json() == []
        assert client.post(f"/slots/{slot_id}/bookings").status_code == 409


def test_concurrent_claim_and_expired_hold_reuse(
    slot_data: tuple[Settings, UUID, str, datetime],
) -> None:
    """Allow one simultaneous claim and let another patient reclaim the expired slot."""
    settings, slot_id, provider, _ = slot_data
    first_app = create_app(settings)
    second_app = create_app(settings)
    # Give the second app a distinct patient so it can compete for the slot.
    second_app.dependency_overrides[get_patient_id] = lambda: "second-patient"
    start = Barrier(2)

    def claim(client: TestClient) -> int:
        """Start the claim once both clients are ready and return its HTTP status."""
        start.wait(timeout=5)
        return int(client.post(f"/slots/{slot_id}/bookings").status_code)

    with TestClient(first_app) as first, TestClient(second_app) as second:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(claim, client) for client in (first, second)]
            assert sorted(result.result(timeout=10) for result in results) == [201, 409]
        engine = create_engine(str(settings.database_url))
        with Session(engine) as session, session.begin():
            session.execute(update(Slot).where(Slot.id == slot_id).values(
                hold_expires_at=func.clock_timestamp() - timedelta(seconds=1)
            ))
        assert second.get("/slots", params={"provider_id": provider}).json()[0]["id"] == str(slot_id)
        assert second.post(f"/slots/{slot_id}/bookings").status_code == 201
        with Session(engine) as session:
            bookings = session.scalars(select(Booking).where(Booking.slot_id == slot_id)).all()
            assert sorted(booking.status for booking in bookings) == [
                BookingStatus.EXPIRED, BookingStatus.HELD
            ]
            assert next(booking for booking in bookings if booking.status == BookingStatus.HELD).patient_id == "second-patient"
        engine.dispose()


def test_slot_routes_are_registered() -> None:
    """Check that OpenAPI exposes availability and hold creation."""
    with TestClient(create_app()) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert "get" in paths["/slots"]
    assert "201" in paths["/slots/{slot_id}/bookings"]["post"]["responses"]


def test_payment_routes_are_registered() -> None:
    """Check that OpenAPI exposes booking lookup and payment."""
    with TestClient(create_app()) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert "get" in paths["/bookings/{booking_id}"]
    assert "post" in paths["/bookings/{booking_id}/payment"]


@pytest.mark.parametrize(
    ("token", "expected", "payment_status"),
    [("mock-success", "CONFIRMED", "SUCCEEDED"), ("mock-failure", "CANCELLED", "FAILED")],
)
def test_payment_persists_and_retries_return_same_result(
    slot_data: tuple[Settings, UUID, str, datetime],
    token: str,
    expected: str,
    payment_status: str,
) -> None:
    """Verify that payment results persist and retries reuse the stored outcome."""
    settings, slot_id, provider, _ = slot_data
    with TestClient(create_app(settings)) as client:
        hold = client.post(f"/slots/{slot_id}/bookings").json()
        route = f"/bookings/{hold['booking_id']}"
        lookup = client.get(route).json()
        assert lookup["status"] == "HELD"
        assert lookup["hold_expires_at"] == hold["hold_expires_at"]
        assert client.post(f"{route}/payment", json={"payment_token": "invalid"}).status_code == 422
        result = client.post(f"{route}/payment", json={"payment_token": token})
        assert result.status_code == 200
        assert result.json()["status"] == expected
        assert result.json()["hold_expires_at"] is None
        assert client.get(route).json() == result.json()
        assert client.post(f"{route}/payment", json={"payment_token": token}).json() == result.json()
        available = client.get("/slots", params={"provider_id": provider}).json()
        if expected == "CANCELLED":
            assert [slot["id"] for slot in available] == [str(slot_id)]
        else:
            assert available == []
            assert client.post(f"/slots/{slot_id}/bookings").status_code == 409

    engine = create_engine(str(settings.database_url))
    with Session(engine) as session:
        booking_id = UUID(hold["booking_id"])
        attempt = session.scalars(select(PaymentAttempt).where(
            PaymentAttempt.booking_id == booking_id
        )).one()
        slot = session.get_one(Slot, slot_id)
        assert slot.status == (SlotStatus.OPEN if expected == "CANCELLED" else SlotStatus.CONFIRMED)
        assert slot.current_booking_id == (None if expected == "CANCELLED" else booking_id)
        assert slot.hold_expires_at is None
        assert attempt.status.value == payment_status
        assert attempt.completed_at is not None
    engine.dispose()


def test_booking_lookup_and_payment_require_owner_and_active_hold(
    slot_data: tuple[Settings, UUID, str, datetime],
) -> None:
    """Reject another patient's requests and payment against an expired hold."""
    settings, slot_id, _, _ = slot_data
    other_app = create_app(settings)
    # Use a different identity for requests made through the second app.
    other_app.dependency_overrides[get_patient_id] = lambda: "other-patient"
    with TestClient(create_app(settings)) as owner, TestClient(other_app) as other:
        hold = owner.post(f"/slots/{slot_id}/bookings").json()
        route = f"/bookings/{hold['booking_id']}"
        payment = {"payment_token": "mock-success"}
        assert other.get(route).status_code == 404
        assert other.post(f"{route}/payment", json=payment).status_code == 404
        engine = create_engine(str(settings.database_url))
        with engine.begin() as connection:
            connection.execute(update(Slot).where(Slot.id == slot_id).values(
                hold_expires_at=func.clock_timestamp() - timedelta(seconds=1)
            ))
        assert owner.get(route).json()["status"] == "EXPIRED"
        assert owner.post(f"{route}/payment", json=payment).status_code == 409
        new_hold = other.post(f"/slots/{slot_id}/bookings").json()
        assert owner.post(f"{route}/payment", json=payment).status_code == 409
        assert other.get(f"/bookings/{new_hold['booking_id']}").json()["status"] == "HELD"
        engine.dispose()


def test_late_gateway_success_leaves_new_hold_untouched(
    slot_data: tuple[Settings, UUID, str, datetime],
) -> None:
    """Verify that payment success arriving after reassignment leaves the new hold intact."""
    from backend.services.payment_gateway import get_payment_gateway

    settings, slot_id, _, _ = slot_data
    engine = create_engine(str(settings.database_url))
    owner_app = create_app(settings)
    other_app = create_app(settings)
    # Use a second patient to reclaim the slot while the first one waits.
    other_app.dependency_overrides[get_patient_id] = lambda: "other-patient"

    with TestClient(owner_app) as owner, TestClient(other_app) as other:
        hold = owner.post(f"/slots/{slot_id}/bookings").json()

        class DelayedGateway:
            new_booking_id: str

            def charge(self, reference: str, payment_token: str) -> bool:
                """Expire and reassign the slot before reporting payment success."""
                with engine.begin() as connection:
                    connection.execute(update(Slot).where(Slot.id == slot_id).values(
                        hold_expires_at=func.clock_timestamp() - timedelta(seconds=1)
                    ))
                reclaimed = other.post(f"/slots/{slot_id}/bookings")
                assert reclaimed.status_code == 201
                self.new_booking_id = reclaimed.json()["booking_id"]
                return True

        gateway = DelayedGateway()
        # Have the API use this test gateway for the payment request.
        owner_app.dependency_overrides[get_payment_gateway] = lambda: gateway
        result = owner.post(
            f"/bookings/{hold['booking_id']}/payment",
            json={"payment_token": "mock-success"},
        )
        assert result.status_code == 409
        assert other.get(f"/bookings/{gateway.new_booking_id}").json()["status"] == "HELD"
        with Session(engine) as session:
            assert session.scalar(select(PaymentAttempt).where(
                PaymentAttempt.booking_id == UUID(hold["booking_id"])
            )) is None
    engine.dispose()


def test_cleanup_is_scheduled_and_releases_only_expired_holds(
    slot_data: tuple[Settings, UUID, str, datetime],
) -> None:
    """Verify that scheduled cleanup keeps live holds and releases expired ones."""
    from time import monotonic, sleep

    settings, slot_id, _, _ = slot_data
    settings = settings.model_copy(update={"hold_cleanup_interval_seconds": 1})
    engine = create_engine(str(settings.database_url))
    try:
        with TestClient(create_app(settings)) as first, TestClient(create_app(settings)):
            hold = first.post(f"/slots/{slot_id}/bookings").json()
            booking_id = UUID(hold["booking_id"])
            # Let a cleanup tick pass while the hold is still active.
            sleep(1.2)
            with Session(engine) as session:
                assert session.get_one(Slot, slot_id).status == SlotStatus.HELD

            with engine.begin() as connection:
                connection.execute(update(Slot).where(Slot.id == slot_id).values(
                    hold_expires_at=func.clock_timestamp() - timedelta(seconds=1)
                ))

            deadline = monotonic() + 5
            while True:
                with Session(engine) as session:
                    slot = session.get_one(Slot, slot_id)
                    if slot.status == SlotStatus.OPEN:
                        assert slot.current_booking_id is None
                        assert slot.hold_expires_at is None
                        assert session.get_one(Booking, booking_id).status == BookingStatus.EXPIRED
                        break
                assert monotonic() < deadline, "Expired hold was not released by cleanup"
                sleep(0.05)

            assert first.post(f"/slots/{slot_id}/bookings").status_code == 201
    finally:
        engine.dispose()
