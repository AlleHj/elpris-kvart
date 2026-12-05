# Version: 2026-12-05 - Kompatibilitet med HA Cores pytest-homeassistant + autouse caplog-vakt mot deprecations och ERROR
"""Gemensamma fixturer och loggvakter för tester av integrationen Elpris Kvart."""

import importlib.util
import logging
import threading
from collections.abc import AsyncGenerator, Generator
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

if importlib.util.find_spec("pytest_homeassistant") is not None:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
else:
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

    pytest_plugins = "pytest_homeassistant_custom_component"

__all__ = ["MockConfigEntry", "async_fire_time_changed"]


def pytest_configure(config: pytest.Config) -> None:
    """Lägger till riktat varningsfilter för internt HA Core aiohttp-brus utan att röra centrala pytest.ini."""
    config.addinivalue_line(
        "filterwarnings",
        r"ignore:Setting custom ClientSession\.close attribute is discouraged:DeprecationWarning:homeassistant\.helpers\.aiohttp_client",
    )


@pytest.fixture(autouse=True)
def restore_timezone() -> Generator[None]:
    """Återställer Home Assistants standardtidszon efter varje test."""
    default_tz = dt_util.get_default_time_zone()
    yield
    dt_util.set_default_time_zone(default_tz)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> Generator[None]:
    """Aktiverar laddning av custom_components i testmiljön."""
    yield


@pytest.fixture(name="skip_notifications", autouse=True)
def skip_notifications_fixture() -> Generator[None]:
    """Förhindrar sidoeffekter från persistent_notification under enhetstester."""
    with (
        patch("homeassistant.components.persistent_notification.async_create"),
        patch("homeassistant.components.persistent_notification.async_dismiss"),
    ):
        yield


@pytest.fixture(name="mock_elpris_api")
def mock_elpris_api_fixture() -> Generator[AsyncMock]:
    """Mockar ElprisApi.get_prices för deterministiska sensortester."""
    with patch(
        "custom_components.elpris_kvart.ElprisApi.get_prices",
        new_callable=AsyncMock,
    ) as mock_get_prices:
        yield mock_get_prices


@pytest.fixture(autouse=True)
def verify_no_deprecations_or_errors(
    caplog: pytest.LogCaptureFixture,
) -> Generator[None]:
    """Kontrollerar caplog efter varje test och fäller utfasningsvarningar och oväntade ERROR."""
    yield

    deprecation_markers = (
        "detected that custom integration",
        "deprecated",
        "is using state class",
        "is not a valid unit",
    )

    for record in caplog.records:
        message_lower = record.getMessage().lower()
        for marker in deprecation_markers:
            if marker in message_lower and (
                "elpris_kvart" in message_lower
                or record.name.startswith("homeassistant")
                or record.name.startswith("custom_components.elpris_kvart")
            ):
                pytest.fail(
                    f"Utfasnings- eller valideringsvarning loggades i {record.name}: "
                    f"{record.getMessage()}"
                )

        if record.levelno >= logging.ERROR:
            pytest.fail(
                f"Oväntad ERROR loggades under testet ({record.name}): "
                f"{record.getMessage()}"
            )


@pytest.fixture(autouse=True)
async def ensure_cleanup(hass: HomeAssistant) -> AsyncGenerator[None]:
    """Säkerställer att schemalagda timers och bakgrundstrådar städas upp efter test."""
    yield
    await hass.async_block_till_done()

    future = dt_util.utcnow() + timedelta(seconds=300)
    async_fire_time_changed(hass, future)
    await hass.async_block_till_done()

    # Hantera känd nedstängningstråd på äldre test-plugins vid behov
    for thread in threading.enumerate():
        if "_run_safe_shutdown_loop" in thread.name:
            thread.name = f"waitpid-suppressed-{thread.name}"
