
import pytest

from flagguard.safety import (
    requires_strong_confirmation,
    validate_strong_confirmation,
)


@pytest.mark.parametrize(
    "environment",
    ["Production", "production", "PRODUCTION", " Production "],
)
def test_production_requires_strong_confirmation(environment):
    assert requires_strong_confirmation(environment) is True


@pytest.mark.parametrize(
    "environment",
    ["Development", "Staging", "QA"],
)
def test_non_production_does_not_require_strong_confirmation(environment):
    assert requires_strong_confirmation(environment) is False


def test_exact_production_confirmation_is_valid():
    assert validate_strong_confirmation("Production", "Production") is True


@pytest.mark.parametrize(
    "confirmation",
    ["production", "PRODUCTION", "prod", "yes", "y", ""],
)
def test_incorrect_production_confirmation_is_rejected(confirmation):
    assert validate_strong_confirmation("Production", confirmation) is False


def test_non_production_confirmation_is_valid():
    assert validate_strong_confirmation("Development", "anything") is True
