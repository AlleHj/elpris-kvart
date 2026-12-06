# Version: 2026-12-06 - Verifiering av oförändrade konfigurationsfält samt omladdning av momssensorer vid OptionsFlow
"""Tester för konfigurations- och alternativflödet i Elpris Kvart."""

import logging
from unittest.mock import AsyncMock

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries, data_entry_flow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.elpris_kvart.const import (
    CONF_PRICE_AREA,
    CONF_SURCHARGE_ORE,
    DOMAIN,
)

from .conftest import MockConfigEntry

SAMPLE_PRICES = [
    {
        "SEK_per_kWh": 0.50,
        "time_start": "2023-10-25T12:00:00+00:00",
        "time_end": "2023-10-25T12:15:00+00:00",
    }
]


async def test_successful_config_flow_loads_full_integration(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Testar att konfigurationsflödet skapar posten med exakt 2 fält, laddar alla 13 sensorer och loggar 0 fel."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:00:00+00:00")
    mock_elpris_api.return_value = SAMPLE_PRICES
    caplog.set_level(logging.WARNING)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    # Säkerställ att inga extra inställningsval har tillkommit i formuläret
    schema_field_names = {str(key) for key in result["data_schema"].schema}
    assert schema_field_names == {CONF_PRICE_AREA, CONF_SURCHARGE_ORE}

    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_PRICE_AREA: "SE3",
            CONF_SURCHARGE_ORE: 5.0,
        },
    )
    await hass.async_block_till_done()

    assert result2["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Elpris Kvart (SE3)"
    assert result2["data"] == {
        CONF_PRICE_AREA: "SE3",
        CONF_SURCHARGE_ORE: 5.0,
    }

    entry = result2["result"]
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert entry.runtime_data is not None

    ent_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(ent_reg, entry.entry_id)
    assert len(entries) == 13

    # Verifiera explicit i caplog att inga ERROR eller deprecated-varningar loggats
    error_logs = [r for r in caplog.records if r.levelno >= logging.ERROR]
    deprecated_logs = [
        r for r in caplog.records if "deprecated" in r.getMessage().lower()
    ]
    assert error_logs == []
    assert deprecated_logs == []


async def test_duplicate_price_area_aborts(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
) -> None:
    """Testar att dubblettkonfiguration för samma elområde avbryts med already_configured."""
    mock_elpris_api.return_value = SAMPLE_PRICES
    existing_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="elpris_kvart_config_se3",
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 0.0},
    )
    existing_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_PRICE_AREA: "SE3",
            CONF_SURCHARGE_ORE: 2.0,
        },
    )

    assert result2["type"] is data_entry_flow.FlowResultType.ABORT
    assert result2["reason"] == "already_configured"


async def test_invalid_surcharge(hass: HomeAssistant) -> None:
    """Testar att negativt påslag avvisas av schemavalideringen med InvalidData."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    with pytest.raises(data_entry_flow.InvalidData) as err_info:
        await hass.config_entries.flow.async_configure(
            result["flow_id"],
            user_input={
                CONF_PRICE_AREA: "SE3",
                CONF_SURCHARGE_ORE: -1.0,
            },
        )

    assert "surcharge_ore" in str(err_info.value.schema_errors)


async def test_options_flow_updates_surcharge_and_reloads(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Testar att OptionsFlow har exakt 1 fält och uppdaterar påslag både exkl. och inkl. moms."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:00:00+00:00")
    mock_elpris_api.return_value = SAMPLE_PRICES

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 10.0},
        options={CONF_SURCHARGE_ORE: 10.0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    init_result = await hass.config_entries.options.async_init(entry.entry_id)
    assert init_result["type"] is data_entry_flow.FlowResultType.FORM
    assert init_result["step_id"] == "init"
    options_field_names = {str(key) for key in init_result["data_schema"].schema}
    assert options_field_names == {CONF_SURCHARGE_ORE}

    save_result = await hass.config_entries.options.async_configure(
        init_result["flow_id"],
        user_input={CONF_SURCHARGE_ORE: 25.5},
    )
    await hass.async_block_till_done()

    assert save_result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SURCHARGE_ORE] == 25.5

    surcharge_state = hass.states.get("sensor.elpris_kvart_se3_spotpris_paslag_ore_kwh")
    assert surcharge_state is not None
    assert float(surcharge_state.state) == pytest.approx(25.5)

    surcharge_vat_state = hass.states.get(
        "sensor.elpris_kvart_se3_spotpris_paslag_inkl_moms_ore_kwh"
    )
    assert surcharge_vat_state is not None
    # 25.5 * 1.25 = 31.875 -> 31.88 (avrundat till 2 decimaler)
    assert float(surcharge_vat_state.state) == pytest.approx(31.88)

    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


async def test_config_flow_defensive_validation(hass: HomeAssistant) -> None:
    """Testar den interna valideringsmetoden mot ogiltigt elområde och felaktiga värden."""
    from custom_components.elpris_kvart.config_flow import ElprisKvartConfigFlow

    flow = ElprisKvartConfigFlow()
    flow.hass = hass

    assert (
        await flow._validate_input({CONF_PRICE_AREA: "SE9", CONF_SURCHARGE_ORE: 0.0})
        is False
    )
    assert (
        await flow._validate_input({CONF_PRICE_AREA: "SE1", CONF_SURCHARGE_ORE: -5.0})
        is False
    )
    assert (
        await flow._validate_input(
            {CONF_PRICE_AREA: "SE1", CONF_SURCHARGE_ORE: "ej_tal"}
        )
        is False
    )
    assert (
        await flow._validate_input({CONF_PRICE_AREA: "SE1", CONF_SURCHARGE_ORE: 2.5})
        is True
    )
