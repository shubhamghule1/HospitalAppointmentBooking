import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.config import Settings
from backend.dependencies import get_patient_id
from backend.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_hold_duration_defaults_and_can_be_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SLOT_HOLD_SECONDS", raising=False)
    assert Settings().slot_hold_seconds == 300
    monkeypatch.setenv("SLOT_HOLD_SECONDS", "45")
    assert Settings().slot_hold_seconds == 45


@pytest.mark.parametrize("timeout", ["0", "-1", "invalid"])
def test_invalid_hold_duration_is_rejected(monkeypatch: pytest.MonkeyPatch, timeout: str) -> None:
    monkeypatch.setenv("SLOT_HOLD_SECONDS", timeout)
    with pytest.raises(ValidationError, match="slot_hold_seconds"):
        Settings()


def test_mock_patient_can_be_overridden() -> None:
    test_app = FastAPI()

    @test_app.get("/patient")
    def patient(patient_id: str = Depends(get_patient_id)) -> dict[str, str]:
        return {"patient_id": patient_id}

    with TestClient(test_app) as client:
        assert client.get("/patient").json() == {"patient_id": "demo-patient"}
        test_app.dependency_overrides[get_patient_id] = lambda: "other-patient"
        assert client.get("/patient").json() == {"patient_id": "other-patient"}
