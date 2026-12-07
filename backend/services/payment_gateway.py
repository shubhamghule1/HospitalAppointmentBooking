from enum import StrEnum
from typing import Protocol


class MockPaymentToken(StrEnum):
    SUCCESS = "mock-success"
    FAILURE = "mock-failure"


class PaymentGateway(Protocol):
    def charge(self, reference: str, payment_token: str) -> bool:
        """Return the definitive charge outcome. Retries must reuse the reference."""
        ...


class MockPaymentGateway:
    def charge(self, reference: str, payment_token: str) -> bool:
        """Simulate the outcome encoded in the token without charging anything."""
        return MockPaymentToken(payment_token) == MockPaymentToken.SUCCESS


def get_payment_gateway() -> PaymentGateway:
    """Supply the mock payment gateway used by the API."""
    return MockPaymentGateway()
