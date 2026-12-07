# Version: 2026-12-07 - Auto-bump-säker versionskontroll mot manifest.json samt tester för samtliga 13 sensorer
"""Tester för Elpris Kvart sensorer, momsberäkningar, dagens snittpris, koordinator och API-klient."""

import json
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.elpris_kvart import ElprisApi
from custom_components.elpris_kvart.const import (
    CONF_PRICE_AREA,
    CONF_SURCHARGE_ORE,
    DOMAIN,
    INTEGRATION_VERSION,
)

from .conftest import MockConfigEntry, async_fire_time_changed

MANIFEST_VERSION: str = str(
    json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "custom_components"
            / "elpris_kvart"
            / "manifest.json"
        ).read_text(encoding="utf-8")
    )["version"]
)

MOCK_PRICES_UTC = [
    {
        "SEK_per_kWh": 0.50,
        "time_start": "2023-10-25T00:00:00+00:00",
        "time_end": "2023-10-25T00:15:00+00:00",
    },
    {
        "SEK_per_kWh": 2.00,
        "time_start": "2023-10-25T12:00:00+00:00",
        "time_end": "2023-10-25T12:15:00+00:00",
    },
    {
        "SEK_per_kWh": 2.00,
        "time_start": "2023-10-25T12:15:00+00:00",
        "time_end": "2023-10-25T12:30:00+00:00",
    },
    {
        "SEK_per_kWh": 2.00,
        "time_start": "2023-10-25T12:30:00+00:00",
        "time_end": "2023-10-25T12:45:00+00:00",
    },
    {
        "SEK_per_kWh": 2.00,
        "time_start": "2023-10-25T12:45:00+00:00",
        "time_end": "2023-10-25T13:00:00+00:00",
    },
    {
        "SEK_per_kWh": 0.10,
        "time_start": "2023-10-25T13:00:00+00:00",
        "time_end": "2023-10-25T13:15:00+00:00",
    },
]

MOCK_TOMORROW_PRICES_UTC = [
    {
        "SEK_per_kWh": 0.80,
        "time_start": "2023-10-26T00:00:00+00:00",
        "time_end": "2023-10-26T00:15:00+00:00",
    },
    {
        "SEK_per_kWh": 1.20,
        "time_start": "2023-10-26T12:00:00+00:00",
        "time_end": "2023-10-26T12:15:00+00:00",
    },
]


async def test_full_integration_all_13_sensors_device_info_and_unload(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Laddar hela integrationen och verifierar samtliga 13 sensorer, moms, snittpris, DeviceInfo och unload."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:15:00+00:00")
    mock_elpris_api.return_value = MOCK_PRICES_UTC
    caplog.set_level(logging.WARNING)

    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 10.0},
        options={CONF_SURCHARGE_ORE: 10.0},
    )
    config_entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    # Verifiera exakt 13 registrerade entiteter
    ent_reg = er.async_get(hass)
    registered_entities = er.async_entries_for_config_entry(
        ent_reg, config_entry.entry_id
    )
    assert len(registered_entities) == 13

    # Vid kl. 12:15 UTC är spot = 2.00 SEK (200.0 öre), påslag = 10.0 öre (0.10 SEK),
    # och dagens snitt = (50 + 200*4 + 10) / 6 = 143.33 öre/kWh.
    expected_states = {
        # 6 sensorer exkl. moms
        "sensor.elpris_kvart_se3_spotpris_i_ore_kwh": 200.0,
        "sensor.elpris_kvart_se3_spotpris_paslag_i_ore_kwh": 210.0,
        "sensor.elpris_kvart_se3_spotpris_i_sek_kwh": 2.0,
        "sensor.elpris_kvart_se3_spotpris_paslag_i_sek_kwh": 2.1,
        "sensor.elpris_kvart_se3_spotpris_paslag_ore_kwh": 10.0,
        "sensor.elpris_kvart_se3_spotpris_paslag_sek_kwh": 0.1,
        # 6 sensorer inkl. 25 % moms ((spot + påslag) * 1.25 på totalprissensorerna)
        "sensor.elpris_kvart_se3_spotpris_inkl_moms_i_ore_kwh": 250.0,
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_i_ore_kwh": 262.5,
        "sensor.elpris_kvart_se3_spotpris_inkl_moms_i_sek_kwh": 2.5,
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_i_sek_kwh": 2.625,
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_ore_kwh": 12.5,
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_sek_kwh": 0.125,
        # 1 sensor för dagens snittpris exkl. moms i öre/kWh
        "sensor.elpris_kvart_se3_dagens_snittpris_i_ore_kwh": 143.33,
    }
    for entity_id, expected_val in expected_states.items():
        state = hass.states.get(entity_id)
        assert state is not None, f"Saknar sensor: {entity_id}"
        assert float(state.state) == pytest.approx(expected_val), (
            f"Fel värde på {entity_id}: {state.state} != {expected_val}"
        )

    # Kontrollera attribut på Spotpris + påslag inkl. moms
    total_vat_ore = hass.states.get(
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_i_ore_kwh"
    )
    assert total_vat_ore is not None
    assert total_vat_ore.attributes["spot_price_ore"] == pytest.approx(250.0)
    assert total_vat_ore.attributes["surcharge_applied_ore"] == pytest.approx(12.5)

    # Kontrollera DeviceInfo i enhetsregistret mot primärkällan manifest.json (auto-bump-säkert)
    device_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(device_reg, config_entry.entry_id)
    assert len(devices) == 1
    device = devices[0]
    assert device.sw_version == MANIFEST_VERSION
    assert isinstance(device.sw_version, str)
    assert device.entry_type is dr.DeviceEntryType.SERVICE

    # Verifiera ren avladdning av integrationen
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED

    # Explicit caplog-kontroll: inga ERROR eller deprecated-varningar
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []
    assert [r for r in caplog.records if "deprecated" in r.getMessage().lower()] == []


async def test_sensor_update_on_time_change_exkl_and_inkl_vat(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Testar att både exkl.- och inkl.-momssensorer uppdateras vid kvartsskifte (12:59 -> 13:00)."""
    await hass.config.async_set_time_zone("UTC")

    initial_time = datetime(2023, 10, 25, 12, 59, 0, tzinfo=UTC)
    freezer.move_to(initial_time)
    mock_elpris_api.return_value = MOCK_PRICES_UTC

    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 10.0},
        options={CONF_SURCHARGE_ORE: 10.0},
    )
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state_exkl = hass.states.get("sensor.elpris_kvart_se3_spotpris_i_ore_kwh")
    state_vat = hass.states.get("sensor.elpris_kvart_se3_spotpris_inkl_moms_i_ore_kwh")
    state_total_vat = hass.states.get(
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_i_ore_kwh"
    )
    assert state_exkl is not None and float(state_exkl.state) == pytest.approx(200.0)
    assert state_vat is not None and float(state_vat.state) == pytest.approx(250.0)
    assert state_total_vat is not None and float(
        state_total_vat.state
    ) == pytest.approx(262.5)

    new_time = initial_time + timedelta(minutes=1, seconds=1)
    freezer.move_to(new_time)
    async_fire_time_changed(hass, new_time)
    await hass.async_block_till_done()

    # Kl. 13:00 är spot = 10.0 öre -> inkl. moms = 12.5 öre, total inkl. moms = (10 + 10) * 1.25 = 25.0 öre
    state_exkl = hass.states.get("sensor.elpris_kvart_se3_spotpris_i_ore_kwh")
    state_vat = hass.states.get("sensor.elpris_kvart_se3_spotpris_inkl_moms_i_ore_kwh")
    state_total_vat = hass.states.get(
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_i_ore_kwh"
    )
    assert state_exkl is not None and float(state_exkl.state) == pytest.approx(10.0)
    assert state_vat is not None and float(state_vat.state) == pytest.approx(12.5)
    assert state_total_vat is not None and float(
        state_total_vat.state
    ) == pytest.approx(25.0)


async def test_sensor_attributes_and_daily_average_rollover_at_midnight(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar attribut inkl. moms samt att dagens snittpris sätts direkt vid nedladdning och skiftar vid midnatt."""
    await hass.config.async_set_time_zone("UTC")
    # Vid 14:15 UTC saknas en specifik kvartspost i MOCK_PRICES_UTC, men dagens snittpris ska ändå finnas direkt!
    start_time = datetime(2023, 10, 25, 14, 15, 0, tzinfo=UTC)
    freezer.move_to(start_time)

    def _side_effect(target_date: date) -> list[dict[str, object]]:
        """Returnerar mockade prislistor beroende på efterfrågat datum."""
        if target_date == date(2023, 10, 25):
            return MOCK_PRICES_UTC
        if target_date == date(2023, 10, 26):
            return MOCK_TOMORROW_PRICES_UTC
        return []

    mock_elpris_api.side_effect = _side_effect

    config_entry = MockConfigEntry(domain=DOMAIN, data={CONF_PRICE_AREA: "SE3"})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # Kontrollera spot-attribut exkl. moms
    state_ore = hass.states.get("sensor.elpris_kvart_se3_spotpris_i_ore_kwh")
    assert state_ore is not None
    attrs_ore = state_ore.attributes
    assert attrs_ore["max_price_today_ore"] == 200.0
    assert attrs_ore["min_price_today_ore"] == 10.0
    assert attrs_ore["max_price_tomorrow_ore"] == 120.0
    assert attrs_ore["min_price_tomorrow_ore"] == 80.0

    # Kontrollera spot-attribut inkl. 25 % moms
    state_ore_vat = hass.states.get(
        "sensor.elpris_kvart_se3_spotpris_inkl_moms_i_ore_kwh"
    )
    assert state_ore_vat is not None
    attrs_ore_vat = state_ore_vat.attributes
    assert attrs_ore_vat["max_price_today_ore"] == pytest.approx(250.0)
    assert attrs_ore_vat["min_price_today_ore"] == pytest.approx(12.5)
    assert attrs_ore_vat["max_price_tomorrow_ore"] == pytest.approx(150.0)
    assert attrs_ore_vat["min_price_tomorrow_ore"] == pytest.approx(100.0)

    state_sek_vat = hass.states.get(
        "sensor.elpris_kvart_se3_spotpris_inkl_moms_i_sek_kwh"
    )
    assert state_sek_vat is not None
    attrs_sek_vat = state_sek_vat.attributes
    assert attrs_sek_vat["max_price_today_sek"] == pytest.approx(2.5)
    assert attrs_sek_vat["min_price_today_sek"] == pytest.approx(0.125)
    assert attrs_sek_vat["max_price_tomorrow_sek"] == pytest.approx(1.5)
    assert attrs_sek_vat["min_price_tomorrow_sek"] == pytest.approx(1.0)

    # Kontrollera att Dagens snittpris sattes direkt vid nedladdning (143.33 öre) + morgondagens snitt (100.0 öre)
    avg_state = hass.states.get("sensor.elpris_kvart_se3_dagens_snittpris_i_ore_kwh")
    assert avg_state is not None
    assert float(avg_state.state) == pytest.approx(143.33)
    assert avg_state.attributes["price_points_today"] == 6
    assert avg_state.attributes["min_price_today_ore"] == pytest.approx(10.0)
    assert avg_state.attributes["max_price_today_ore"] == pytest.approx(200.0)
    assert avg_state.attributes["tomorrow_average_price_ore"] == pytest.approx(100.0)

    # Simulera dygnsskifte till midnatt 2023-10-26 00:00:01 UTC -> snittet skiftar direkt till 100.0 öre
    midnight_next_day = datetime(2023, 10, 26, 0, 0, 1, tzinfo=UTC)
    freezer.move_to(midnight_next_day)
    async_fire_time_changed(hass, midnight_next_day)
    await hass.async_block_till_done()

    avg_state_next_day = hass.states.get(
        "sensor.elpris_kvart_se3_dagens_snittpris_i_ore_kwh"
    )
    assert avg_state_next_day is not None
    assert float(avg_state_next_day.state) == pytest.approx(100.0)
    assert avg_state_next_day.attributes["price_points_today"] == 2


async def test_tomorrow_fetch_retry_interval_on_404(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Testar att koordinatorn byter till 30 minuters retry-intervall när morgondagens priser saknas."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 14:05:00+00:00")

    def _side_effect(target_date: date) -> list[dict[str, object]] | None:
        """Returnerar dagens priser men None för morgondagen (simulerar 404)."""
        if target_date == date(2023, 10, 25):
            return MOCK_PRICES_UTC
        return None

    mock_elpris_api.side_effect = _side_effect

    config_entry = MockConfigEntry(domain=DOMAIN, data={CONF_PRICE_AREA: "SE3"})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = config_entry.runtime_data
    assert coordinator.update_interval == timedelta(minutes=30)


async def test_elpris_api_client_responses(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Testar ElprisApi.get_prices vid HTTP 200, 404, TimeoutError och nätverksfel."""
    mock_response = AsyncMock()
    mock_response.status = 200
    mock_response.raise_for_status = MagicMock()
    mock_response.json = AsyncMock(return_value=MOCK_PRICES_UTC)

    context_manager = AsyncMock()
    context_manager.__aenter__.return_value = mock_response
    context_manager.__aexit__.return_value = False

    session = MagicMock(spec=aiohttp.ClientSession)
    session.get.return_value = context_manager

    api = ElprisApi(session, "SE3")
    result = await api.get_prices(date(2023, 10, 25))
    assert result == MOCK_PRICES_UTC

    # 404 returnerar None utan fel
    mock_response.status = 404
    assert await api.get_prices(date(2023, 10, 26)) is None

    # TimeoutError returnerar None
    context_manager.__aenter__.side_effect = TimeoutError
    assert await api.get_prices(date(2023, 10, 26)) is None

    # ClientError returnerar None och loggar kontrollerat fel
    context_manager.__aenter__.side_effect = aiohttp.ClientError("Nätverksfel")
    assert await api.get_prices(date(2023, 10, 26)) is None
    assert any(r.levelno == logging.ERROR for r in caplog.records)
    caplog.clear()

    # Icke-lista i JSON-svar returnerar None utan krasch
    context_manager.__aenter__.side_effect = None
    mock_response.status = 200
    mock_response.json = AsyncMock(return_value={"fel": "format"})
    assert await api.get_prices(date(2023, 10, 25)) is None


async def test_coordinator_parsing_edge_cases_and_cleanup(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Testar filtrering av ogiltiga prisposter, dygnsreset före kl. 14 och rensning av gammal snittdata."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 10:00:00+00:00")

    mixed_prices = [
        *MOCK_PRICES_UTC,
        {"SEK_per_kWh": "ogiltig", "time_start": "2023-10-25T01:00:00+00:00"},
        {"SEK_per_kWh": 0.4, "time_start": "ej-ett-datum"},
        {"SEK_per_kWh": 0.4, "time_start": "2023-10-24T22:00:00+00:00"},
    ]
    mock_elpris_api.return_value = mixed_prices

    config_entry = MockConfigEntry(domain=DOMAIN, data={CONF_PRICE_AREA: "SE4"})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = config_entry.runtime_data
    assert len(coordinator.data[date(2023, 10, 25)]) == 6
    assert coordinator.daily_average_ore[date(2023, 10, 25)] == pytest.approx(143.33)

    # Simulera gammal prisdata (> 2 dygn gammal) och dygnsreset före kl. 14:00
    old_date = date(2023, 10, 20)
    coordinator.all_prices[old_date] = MOCK_PRICES_UTC
    coordinator.daily_average_ore[old_date] = 143.33
    coordinator.tomorrow_prices_successfully_fetched_for_date = date(2023, 10, 25)
    coordinator.update_interval = timedelta(minutes=30)

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert old_date not in coordinator.all_prices
    assert old_date not in coordinator.daily_average_ore
    assert coordinator.tomorrow_prices_successfully_fetched_for_date is None
    assert coordinator.update_interval == timedelta(hours=1)


async def test_device_info_sw_version_fallback_when_manifest_version_missing(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar att sw_version faller tillbaka på INTEGRATION_VERSION om integration.version saknas."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:15:00+00:00")
    mock_elpris_api.return_value = MOCK_PRICES_UTC

    fake_integration = MagicMock()
    fake_integration.version = None

    config_entry = MockConfigEntry(domain=DOMAIN, data={CONF_PRICE_AREA: "SE2"})
    config_entry.add_to_hass(hass)

    with patch(
        "custom_components.elpris_kvart.async_get_integration",
        AsyncMock(return_value=fake_integration),
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

    device_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(device_reg, config_entry.entry_id)
    assert len(devices) == 1
    assert devices[0].sw_version == INTEGRATION_VERSION
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
