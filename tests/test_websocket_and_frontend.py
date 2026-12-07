# Version: 2026-12-06 - Enhetstester för WebSocket-historik, LRU-cache, 7-dagarsöversikt och statisk frontend-registrering
"""Tester för Elpris Kvart WebSocket-API, LRU-historikcache och registrering av Lovelace-kortet."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.core import HomeAssistant

from custom_components.elpris_kvart.const import (
    CARD_URL_PATH,
    CONF_PRICE_AREA,
    CONF_SURCHARGE_ORE,
    DOMAIN,
    MAX_HISTORY_CACHE_DAYS,
    VAT_MULTIPLIER,
    WS_TYPE_CONFIG_INFO,
    WS_TYPE_GET_DAY_PRICES,
    WS_TYPE_GET_PERIOD_SUMMARY,
    WS_TYPE_GET_RANGE_PRICES,
)
from custom_components.elpris_kvart.frontend import (
    DATA_CARD_REGISTERED,
    async_register_frontend,
    get_card_file_path,
)

from .conftest import MockConfigEntry


def _make_day_prices_utc(day_iso: str, base_sek: float) -> list[dict[str, Any]]:
    """Skapar en deterministisk prislista för ett angivet UTC-datum.

    Args:
        day_iso: Datum på formatet YYYY-MM-DD.
        base_sek: Baspris i SEK/kWh för dygnet.

    Returns:
        En lista med tre kvartsposter under det angivna dygnet.
    """
    return [
        {
            "SEK_per_kWh": round(base_sek, 4),
            "time_start": f"{day_iso}T00:00:00+00:00",
            "time_end": f"{day_iso}T00:15:00+00:00",
        },
        {
            "SEK_per_kWh": round(base_sek + 0.30, 4),
            "time_start": f"{day_iso}T12:00:00+00:00",
            "time_end": f"{day_iso}T12:15:00+00:00",
        },
        {
            "SEK_per_kWh": round(base_sek + 0.60, 4),
            "time_start": f"{day_iso}T18:00:00+00:00",
            "time_end": f"{day_iso}T18:15:00+00:00",
        },
    ]


async def _invoke_ws_command(
    hass: HomeAssistant,
    raw_msg: dict[str, Any],
) -> tuple[dict[str, Any] | None, tuple[str, str] | None]:
    """Validerar och kör ett registrerat WebSocket-kommando mot en mockad ActiveConnection.

    Args:
        hass: Home Assistant-instansen där kommandot har registrerats.
        raw_msg: Inkommande WebSocket-meddelande inklusive id och type.

    Returns:
        En tupel med (result_payload, error_tuple) beroende på kommandots utfall.
    """
    handlers = hass.data["websocket_api"]
    cmd_type = str(raw_msg["type"])
    handler, schema = handlers[cmd_type]

    validated_msg = schema(raw_msg) if schema is not False else raw_msg
    connection = MagicMock()
    captured_result: dict[str, Any] | None = None
    captured_error: tuple[str, str] | None = None

    def _on_result(msg_id: int, payload: dict[str, Any]) -> None:
        """Sparar WebSocket-svaret från send_result."""
        nonlocal captured_result
        assert msg_id == raw_msg["id"]
        captured_result = payload

    def _on_error(msg_id: int, code: str, message: str) -> None:
        """Sparar felkoden och felmeddelandet från send_error."""
        nonlocal captured_error
        assert msg_id == raw_msg["id"]
        captured_error = (code, message)

    connection.send_result.side_effect = _on_result
    connection.send_error.side_effect = _on_error

    handler(hass, connection, validated_msg)
    await hass.async_block_till_done(wait_background_tasks=True)
    return captured_result, captured_error


async def test_ws_config_info_and_area_resolution(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar att config_info listar samtliga konfigurerade elområden med rätt påslag och moms."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 15:00:00+00:00")

    def _api_by_date(target_date: date) -> list[dict[str, Any]]:
        """Returnerar prisdata för både idag och imorgon."""
        return _make_day_prices_utc(target_date.isoformat(), 0.40)

    mock_elpris_api.side_effect = _api_by_date

    entry_se3 = MockConfigEntry(
        domain=DOMAIN,
        title="Elpris Kvart (SE3)",
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 8.5},
        options={CONF_SURCHARGE_ORE: 8.5},
    )
    entry_se4 = MockConfigEntry(
        domain=DOMAIN,
        title="Elpris Kvart (SE4)",
        data={CONF_PRICE_AREA: "SE4", CONF_SURCHARGE_ORE: 12.0},
        options={CONF_SURCHARGE_ORE: 12.0},
    )
    entry_se3.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry_se3.entry_id)
    await hass.async_block_till_done()

    entry_se4.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry_se4.entry_id)
    await hass.async_block_till_done()

    res, err = await _invoke_ws_command(hass, {"id": 1, "type": WS_TYPE_CONFIG_INFO})
    assert err is None
    assert res is not None
    assert res["vat_multiplier"] == VAT_MULTIPLIER
    assert res["today_date"] == "2023-10-25"
    assert len(res["areas"]) == 2
    assert res["areas"][0]["price_area"] == "SE3"
    assert res["areas"][0]["surcharge_ore"] == pytest.approx(8.5)
    assert res["areas"][0]["tomorrow_available"] is True
    assert res["areas"][1]["price_area"] == "SE4"
    assert res["areas"][1]["surcharge_ore"] == pytest.approx(12.0)

    # Slå upp specifikt elområde (SE4) respektive entry_id via get_day_prices
    res_se4, err_se4 = await _invoke_ws_command(
        hass,
        {"id": 2, "type": WS_TYPE_GET_DAY_PRICES, "price_area": "se4"},
    )
    assert err_se4 is None
    assert res_se4 is not None
    assert res_se4["price_area"] == "SE4"
    assert res_se4["surcharge_ore"] == pytest.approx(12.0)

    res_by_id, err_by_id = await _invoke_ws_command(
        hass,
        {"id": 3, "type": WS_TYPE_GET_DAY_PRICES, "entry_id": entry_se3.entry_id},
    )
    assert err_by_id is None
    assert res_by_id is not None
    assert res_by_id["price_area"] == "SE3"


async def test_ws_get_day_prices_history_lru_cache_and_edge_cases(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar historikhämtning, gårdagsdata, 48h-data, LRU-cache och felhantering i get_day_prices."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 10:00:00+00:00")

    call_log: list[date] = []

    def _api_by_date(target_date: date) -> list[dict[str, Any]] | None:
        """Loggar anropade datum och returnerar priser utom för 2023-10-01 som ger None."""
        call_log.append(target_date)
        if target_date == date(2023, 10, 1):
            return None
        return _make_day_prices_utc(target_date.isoformat(), 0.50)

    mock_elpris_api.side_effect = _api_by_date

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 5.0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    call_log.clear()

    # Hämta historiskt datum (2023-10-20) inkl. föregående dygn (2023-10-19)
    res, err = await _invoke_ws_command(
        hass,
        {
            "id": 10,
            "type": WS_TYPE_GET_DAY_PRICES,
            "date": "2023-10-20",
            "include_previous_day": True,
            "include_next_day": False,
        },
    )
    assert err is None
    assert res is not None
    assert res["day"]["date"] == "2023-10-20"
    assert res["day"]["count"] == 3
    assert res["day"]["min_sek"] == pytest.approx(0.50)
    assert res["day"]["avg_sek"] == pytest.approx(0.80)
    assert res["day"]["max_sek"] == pytest.approx(1.10)
    assert res["previous_day"] is not None
    assert res["previous_day"]["date"] == "2023-10-19"
    assert res["next_day"] is None
    assert call_log == [date(2023, 10, 20), date(2023, 10, 19)]

    # Upprepat anrop för samma datum ska serveras direkt ur coordinator.history_cache (0 nya API-anrop)
    call_log.clear()
    res_cached, err_cached = await _invoke_ws_command(
        hass,
        {"id": 11, "type": WS_TYPE_GET_DAY_PRICES, "date": "2023-10-20"},
    )
    assert err_cached is None
    assert res_cached is not None
    assert res_cached["day"]["count"] == 3
    assert call_log == []

    # Före kl. 14:00 ska morgondagen (2023-10-26) och framtida datum (2023-10-29) ge tom lista utan API-anrop
    res_future, _ = await _invoke_ws_command(
        hass,
        {
            "id": 12,
            "type": WS_TYPE_GET_DAY_PRICES,
            "date": "2023-10-25",
            "include_previous_day": False,
            "include_next_day": True,
        },
    )
    assert res_future is not None
    assert res_future["next_day"]["count"] == 0
    assert call_log == []

    res_far_future, _ = await _invoke_ws_command(
        hass,
        {
            "id": 13,
            "type": WS_TYPE_GET_DAY_PRICES,
            "date": "2023-10-29",
            "include_previous_day": False,
        },
    )
    assert res_far_future is not None
    assert res_far_future["day"]["count"] == 0

    # Efter kl. 14:00 ska include_next_day hämta morgondagens priser
    freezer.move_to(datetime(2023, 10, 25, 14, 30, 0, tzinfo=UTC))
    res_48h, _ = await _invoke_ws_command(
        hass,
        {
            "id": 14,
            "type": WS_TYPE_GET_DAY_PRICES,
            "date": "2023-10-25",
            "include_previous_day": False,
            "include_next_day": True,
        },
    )
    assert res_48h is not None
    assert res_48h["next_day"]["count"] == 3
    assert res_48h["tomorrow_available"] is True

    # Saknad prisdata (404 -> None) ger count=0 utan krasch
    res_missing, err_missing = await _invoke_ws_command(
        hass,
        {
            "id": 15,
            "type": WS_TYPE_GET_DAY_PRICES,
            "date": "2023-10-01",
            "include_previous_day": False,
        },
    )
    assert err_missing is None
    assert res_missing is not None
    assert res_missing["day"]["count"] == 0
    assert res_missing["day"]["min_sek"] is None

    # Testa LRU-rensning när fler än MAX_HISTORY_CACHE_DAYS dygn lagras
    coordinator = entry.runtime_data
    for idx in range(MAX_HISTORY_CACHE_DAYS + 5):
        synthetic_day = date(2022, 1, 1) + (date(2022, 1, 2) - date(2022, 1, 1)) * idx
        coordinator._store_in_history_cache(
            synthetic_day, _make_day_prices_utc(synthetic_day.isoformat(), 0.25)
        )
    assert len(coordinator.history_cache) == MAX_HISTORY_CACHE_DAYS
    assert date(2022, 1, 1) not in coordinator.history_cache

    # Testa felkod vid ogiltigt datumformat
    _, err_bad_date = await _invoke_ws_command(
        hass,
        {"id": 16, "type": WS_TYPE_GET_DAY_PRICES, "date": "2023-99-99"},
    )
    assert err_bad_date is not None
    assert err_bad_date[0] == "invalid_date"

    # Testa felkod när ingen ConfigEntry är laddad
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    _, err_unloaded = await _invoke_ws_command(
        hass,
        {"id": 17, "type": WS_TYPE_GET_DAY_PRICES},
    )
    assert err_unloaded is not None
    assert err_unloaded[0] == "not_configured"


async def test_ws_get_period_summary_7_days(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar att get_period_summary returnerar 7 kronologiska dygn med min, medel och max."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:00:00+00:00")

    def _api_by_date(target_date: date) -> list[dict[str, Any]]:
        """Skapar priser som ökar med 0.01 SEK per dagnummer för tydlig verifiering."""
        base = 0.20 + target_date.day * 0.01
        return _make_day_prices_utc(target_date.isoformat(), base)

    mock_elpris_api.side_effect = _api_by_date

    entry = MockConfigEntry(domain=DOMAIN, data={CONF_PRICE_AREA: "SE2"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    res, err = await _invoke_ws_command(
        hass,
        {
            "id": 20,
            "type": WS_TYPE_GET_PERIOD_SUMMARY,
            "end_date": "2023-10-25",
            "days": 7,
        },
    )
    assert err is None
    assert res is not None
    assert res["price_area"] == "SE2"
    assert res["days"] == 7
    summaries = res["days_summary"]
    assert len(summaries) == 7
    assert summaries[0]["date"] == "2023-10-19"
    assert summaries[-1]["date"] == "2023-10-25"
    assert summaries[-1]["min_sek"] == pytest.approx(0.45)
    assert summaries[-1]["avg_sek"] == pytest.approx(0.75)
    assert summaries[-1]["max_sek"] == pytest.approx(1.05)

    # Ogiltigt end_date returnerar invalid_date
    _, err_bad = await _invoke_ws_command(
        hass,
        {"id": 21, "type": WS_TYPE_GET_PERIOD_SUMMARY, "end_date": "felaktigt"},
    )
    assert err_bad is not None
    assert err_bad[0] == "invalid_date"

    # Utan laddad ConfigEntry returneras not_configured
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    _, err_unloaded = await _invoke_ws_command(
        hass,
        {"id": 22, "type": WS_TYPE_GET_PERIOD_SUMMARY},
    )
    assert err_unloaded is not None
    assert err_unloaded[0] == "not_configured"


async def test_ws_get_range_prices_chronological_swap_and_limits(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar att get_range_prices hämtar valfria datumintervall, vänder omvända datum och stoppar > 31 dygn."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:00:00+00:00")

    def _api_by_date(target_date: date) -> list[dict[str, Any]]:
        """Returnerar 3 kvartspunkter per dygn med deterministiskt pris."""
        base = 0.10 + target_date.day * 0.02
        return _make_day_prices_utc(target_date.isoformat(), base)

    mock_elpris_api.side_effect = _api_by_date

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_PRICE_AREA: "SE3", CONF_SURCHARGE_ORE: 6.0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Omvända datum (2023-10-22 .. 2023-10-20) ska sorteras automatiskt till 3 dygn (9 punkter)
    res, err = await _invoke_ws_command(
        hass,
        {
            "id": 30,
            "type": WS_TYPE_GET_RANGE_PRICES,
            "start_date": "2023-10-22",
            "end_date": "2023-10-20",
        },
    )
    assert err is None
    assert res is not None
    assert res["start_date"] == "2023-10-20"
    assert res["end_date"] == "2023-10-22"
    assert res["days_count"] == 3
    assert res["count"] == 9
    assert res["points"][0]["date"] == "2023-10-20"
    assert res["points"][-1]["date"] == "2023-10-22"
    assert res["min_sek"] == pytest.approx(0.50)
    assert res["max_sek"] == pytest.approx(1.14)

    # Intervall längre än 31 dygn ska avvisas med range_too_large
    _, err_large = await _invoke_ws_command(
        hass,
        {
            "id": 31,
            "type": WS_TYPE_GET_RANGE_PRICES,
            "start_date": "2023-09-01",
            "end_date": "2023-10-25",
        },
    )
    assert err_large is not None
    assert err_large[0] == "range_too_large"

    # Tomma eller felaktiga datum ger invalid_date
    _, err_empty = await _invoke_ws_command(
        hass,
        {
            "id": 32,
            "type": WS_TYPE_GET_RANGE_PRICES,
            "start_date": "",
            "end_date": "2023-10-25",
        },
    )
    assert err_empty is not None
    assert err_empty[0] == "invalid_date"

    _, err_invalid = await _invoke_ws_command(
        hass,
        {
            "id": 33,
            "type": WS_TYPE_GET_RANGE_PRICES,
            "start_date": "ogiltigt",
            "end_date": "2023-10-25",
        },
    )
    assert err_invalid is not None
    assert err_invalid[0] == "invalid_date"

    # Ej konfigurerad integration ger not_configured
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    _, err_unloaded = await _invoke_ws_command(
        hass,
        {
            "id": 34,
            "type": WS_TYPE_GET_RANGE_PRICES,
            "start_date": "2023-10-20",
            "end_date": "2023-10-22",
        },
    )
    assert err_unloaded is not None
    assert err_unloaded[0] == "not_configured"


async def test_frontend_card_static_registration_idempotent(
    hass: HomeAssistant,
    tmp_path: Path,
) -> None:
    """Verifierar att async_register_frontend använder StaticPathConfig och add_extra_js_url idempotent."""
    hass.data.pop(DATA_CARD_REGISTERED, None)

    # 1. Saknad JS-fil på disk -> returnerar False utan fel
    missing_file = tmp_path / "missing-card.js"
    with patch(
        "custom_components.elpris_kvart.frontend.get_card_file_path",
        return_value=missing_file,
    ):
        assert await async_register_frontend(hass, "1.6.0") is False

    # 2. Existerande JS-fil men hass.http är None -> returnerar False
    card_file = tmp_path / "elpris-kvart-card.js"
    card_file.write_text("// mock card", encoding="utf-8")
    hass.http = None
    with patch(
        "custom_components.elpris_kvart.frontend.get_card_file_path",
        return_value=card_file,
    ):
        assert await async_register_frontend(hass, "1.6.0") is False

    # 3. Existerande JS-fil, aktiv hass.http och frontend extra_module_url-set initierat
    mock_http = MagicMock()
    mock_http.async_register_static_paths = AsyncMock()
    hass.http = mock_http
    hass.data[DATA_EXTRA_MODULE_URL] = set()

    with patch(
        "custom_components.elpris_kvart.frontend.get_card_file_path",
        return_value=card_file,
    ):
        assert await async_register_frontend(hass, "1.6.0") is True
        # Andra anropet ska vara idempotent och inte registrera dubbelt
        assert await async_register_frontend(hass, "1.6.0") is True

    assert mock_http.async_register_static_paths.await_count == 1
    registered_configs = mock_http.async_register_static_paths.await_args.args[0]
    assert len(registered_configs) == 1
    assert registered_configs[0].url_path == CARD_URL_PATH
    assert registered_configs[0].path == str(card_file)
    assert registered_configs[0].cache_headers is False
    assert any(
        url.startswith(f"{CARD_URL_PATH}?v=1.6.0-")
        for url in hass.data[DATA_EXTRA_MODULE_URL]
    )


async def test_real_card_js_bundle_features_and_setup_registration(
    hass: HomeAssistant,
    mock_elpris_api: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Verifierar att den verkliga elpris-kvart-card.js innehåller alla krav i AC-4 och registreras vid setup."""
    card_path = get_card_file_path()
    assert card_path.is_file(), f"Saknar kortfil på disk: {card_path}"

    js_source = card_path.read_text(encoding="utf-8")
    assert js_source.startswith("// Version: 2026-12-")

    # Kontrollera Web Components, rows: "auto" för Sections, editor och Lovelace customCards-registrering
    required_snippets = [
        'const CARD_TAG = "elpris-kvart-card"',
        'const EDITOR_TAG = "elpris-kvart-card-editor"',
        "const WINDOW_OPTIONS = [0, 2, 3, 4, 5, 6]",
        'rows: "auto"',
        "static getConfigElement()",
        "static getStubConfig()",
        "window.customCards",
        "elpris_kvart/config_info",
        "elpris_kvart/get_day_prices",
        "elpris_kvart/get_period_summary",
        "elpris_kvart/get_range_prices",
        "const PERIOD_PRESET_DAYS = [3, 7, 14, 30]",
        "ekBrushRect",
        "ekMinimapSvg",
        # Alla förvalda standardlägen (default_*)
        "default_unit",
        "default_include_vat",
        "default_include_surcharge",
        "default_show_yesterday",
        "default_view_mode",
        "default_period_days",
        "default_cheapest_window",
        # Alla synlighetsinställningar (show_*) för att dölja knappar/sektioner
        "show_header_live",
        "show_history_controls",
        "show_view_selector",
        "show_zoom_controls",
        "show_unit_toggle",
        "show_vat_toggle",
        "show_surcharge_toggle",
        "show_yesterday_toggle",
        "show_stats_cards",
        "show_cheapest_window",
    ]
    for snippet in required_snippets:
        assert snippet in js_source, f"Saknar nödvändig koddel i kortet: {snippet}"

    # Kontrollera att fullständig setup av integrationen registrerar verkliga kortfilen när hass.http finns
    hass.data.pop(DATA_CARD_REGISTERED, None)
    mock_http = MagicMock()
    mock_http.async_register_static_paths = AsyncMock()
    hass.http = mock_http
    hass.data[DATA_EXTRA_MODULE_URL] = set()

    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2023-10-25 12:00:00+00:00")
    mock_elpris_api.return_value = _make_day_prices_utc("2023-10-25", 0.50)

    entry = MockConfigEntry(domain=DOMAIN, data={CONF_PRICE_AREA: "SE3"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.data.get(DATA_CARD_REGISTERED) is True
    assert mock_http.async_register_static_paths.await_count == 1
    assert any(
        url.startswith(f"{CARD_URL_PATH}?v=")
        for url in hass.data[DATA_EXTRA_MODULE_URL]
    )
