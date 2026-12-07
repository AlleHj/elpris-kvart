# Version: 2026-12-06 - WebSocket-kommandon för elprishistorik, dygnsjämförelse, 48h-vy och 7-dagarsöversikt
"""WebSocket API för det inbyggda dashboard-kortet i Elpris Kvart."""

from __future__ import annotations

import asyncio
from datetime import date as DateObject
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_PRICE_AREA,
    DEFAULT_PRICE_AREA,
    DEFAULT_SUMMARY_DAYS,
    DOMAIN,
    MAX_RANGE_DAYS,
    MAX_SUMMARY_DAYS,
    VAT_MULTIPLIER,
    WS_TYPE_CONFIG_INFO,
    WS_TYPE_GET_DAY_PRICES,
    WS_TYPE_GET_PERIOD_SUMMARY,
    WS_TYPE_GET_RANGE_PRICES,
)

if TYPE_CHECKING:
    from . import ElprisDataUpdateCoordinator, ElprisKvartConfigEntry

SUMMARY_CONCURRENCY_LIMIT = 4
RANGE_CONCURRENCY_LIMIT = 6
SEK_STATS_PRECISION = 6


def _get_loaded_entries(hass: HomeAssistant) -> list[ElprisKvartConfigEntry]:
    """Hämtar samtliga laddade konfigurationsposter för Elpris Kvart.

    Args:
        hass: Home Assistant-instansen.

    Returns:
        En lista med laddade ElprisKvartConfigEntry-poster som har runtime_data satt.
    """
    entries = hass.config_entries.async_entries(DOMAIN)
    return [
        entry
        for entry in entries
        if entry.state is ConfigEntryState.LOADED
        and getattr(entry, "runtime_data", None) is not None
    ]


def _resolve_coordinator(
    hass: HomeAssistant,
    entry_id: str | None = None,
    price_area: str | None = None,
) -> tuple[ElprisKvartConfigEntry, ElprisDataUpdateCoordinator] | None:
    """Slår upp rätt konfigurationspost och datakoordinator utifrån entry_id eller elområde.

    Args:
        hass: Home Assistant-instansen.
        entry_id: Valfritt specifikt entry_id att slå upp.
        price_area: Valfritt elområde (t.ex. SE3) att slå upp.

    Returns:
        En tupel med (entry, coordinator) om en laddad post hittas, annars None.
    """
    loaded_entries = _get_loaded_entries(hass)
    if not loaded_entries:
        return None

    if entry_id:
        for entry in loaded_entries:
            if entry.entry_id == entry_id:
                return entry, entry.runtime_data

    if price_area:
        normalized_area = price_area.strip().upper()
        for entry in loaded_entries:
            entry_area = str(
                entry.data.get(CONF_PRICE_AREA, DEFAULT_PRICE_AREA)
            ).upper()
            if entry_area == normalized_area:
                return entry, entry.runtime_data

    first_entry = loaded_entries[0]
    return first_entry, first_entry.runtime_data


def _parse_iso_date(date_str: str | None) -> DateObject | None:
    """Tolkar en datumsträng på formatet YYYY-MM-DD till ett date-objekt.

    Args:
        date_str: Datumsträng på ISO-format eller None för dagens lokala datum.

    Returns:
        Ett DateObject vid giltigt datum, eller None om strängen är felformaterad.
    """
    if not date_str:
        return dt_util.now().date()
    try:
        return DateObject.fromisoformat(date_str.strip())
    except ValueError:
        return None


def _build_day_payload(
    target_date: DateObject,
    raw_prices: list[dict[str, Any]],
) -> dict[str, Any]:
    """Bygger ett standardiserat dygnssvar med kvartspunkter samt min-, medel- och maxpris.

    Args:
        target_date: Datumet som prislistan avser.
        raw_prices: Validerad prislista i SEK/kWh från koordinatorn.

    Returns:
        Ett JSON-serialiserbart uppslagsverk med punkter och beräknad dygnsstatistik.
    """
    points: list[dict[str, Any]] = []
    sek_values: list[float] = []

    for item in raw_prices:
        try:
            sek_val = float(item["SEK_per_kWh"])
            time_start = str(item["time_start"])
        except (KeyError, TypeError, ValueError):
            continue

        point_entry: dict[str, Any] = {
            "time_start": time_start,
            "sek_per_kwh": round(sek_val, SEK_STATS_PRECISION),
        }
        if item.get("time_end") is not None:
            point_entry["time_end"] = str(item["time_end"])
        points.append(point_entry)
        sek_values.append(sek_val)

    if sek_values:
        min_sek: float | None = round(min(sek_values), SEK_STATS_PRECISION)
        max_sek: float | None = round(max(sek_values), SEK_STATS_PRECISION)
        avg_sek: float | None = round(
            sum(sek_values) / len(sek_values), SEK_STATS_PRECISION
        )
    else:
        min_sek = None
        max_sek = None
        avg_sek = None

    return {
        "date": target_date.isoformat(),
        "count": len(points),
        "min_sek": min_sek,
        "avg_sek": avg_sek,
        "max_sek": max_sek,
        "points": points,
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_TYPE_CONFIG_INFO,
        vol.Optional("entry_id"): str,
        vol.Optional("price_area"): str,
    }
)
@websocket_api.async_response
async def ws_config_info(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Returnerar metadata om samtliga konfigurerade elområden och deras påslag.

    Args:
        hass: Home Assistant-instansen.
        connection: Aktiv WebSocket-anslutning från frontend.
        msg: Inkommande WebSocket-meddelande.
    """
    now_local = dt_util.now()
    today_date = now_local.date()
    tomorrow_date = today_date + timedelta(days=1)

    areas: list[dict[str, Any]] = []
    for entry in _get_loaded_entries(hass):
        coordinator = entry.runtime_data
        tomorrow_prices = coordinator.all_prices.get(tomorrow_date, [])
        areas.append(
            {
                "entry_id": entry.entry_id,
                "price_area": coordinator.price_area,
                "title": entry.title,
                "surcharge_ore": coordinator.get_surcharge_ore(),
                "vat_multiplier": VAT_MULTIPLIER,
                "today_date": today_date.isoformat(),
                "tomorrow_available": bool(tomorrow_prices),
            }
        )

    connection.send_result(
        msg["id"],
        {
            "areas": areas,
            "vat_multiplier": VAT_MULTIPLIER,
            "today_date": today_date.isoformat(),
            "now_iso": now_local.isoformat(),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_TYPE_GET_DAY_PRICES,
        vol.Optional("date"): str,
        vol.Optional("entry_id"): str,
        vol.Optional("price_area"): str,
        vol.Optional("include_previous_day", default=True): bool,
        vol.Optional("include_next_day", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_get_day_prices(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Hämtar kvartspriser för ett valt datum samt valfritt föregående och nästkommande dygn.

    Args:
        hass: Home Assistant-instansen.
        connection: Aktiv WebSocket-anslutning från frontend.
        msg: Inkommande WebSocket-meddelande med datum och visningsflaggor.
    """
    target_date = _parse_iso_date(msg.get("date"))
    if target_date is None:
        connection.send_error(
            msg["id"],
            "invalid_date",
            "Ogiltigt datumformat. Använd YYYY-MM-DD.",
        )
        return

    resolved = _resolve_coordinator(
        hass,
        entry_id=msg.get("entry_id"),
        price_area=msg.get("price_area"),
    )
    if resolved is None:
        connection.send_error(
            msg["id"],
            "not_configured",
            "Ingen aktiv konfiguration för Elpris Kvart hittades.",
        )
        return

    entry, coordinator = resolved
    now_local = dt_util.now()
    today_date = now_local.date()
    tomorrow_date = today_date + timedelta(days=1)

    day_prices = await coordinator.async_get_prices_for_date(target_date)
    result: dict[str, Any] = {
        "entry_id": entry.entry_id,
        "price_area": coordinator.price_area,
        "surcharge_ore": coordinator.get_surcharge_ore(),
        "vat_multiplier": VAT_MULTIPLIER,
        "today_date": today_date.isoformat(),
        "now_iso": now_local.isoformat(),
        "tomorrow_available": bool(coordinator.all_prices.get(tomorrow_date)),
        "day": _build_day_payload(target_date, day_prices),
        "previous_day": None,
        "next_day": None,
    }

    if msg.get("include_previous_day", True):
        prev_date = target_date - timedelta(days=1)
        prev_prices = await coordinator.async_get_prices_for_date(prev_date)
        result["previous_day"] = _build_day_payload(prev_date, prev_prices)

    if msg.get("include_next_day", False):
        next_date = target_date + timedelta(days=1)
        next_prices = await coordinator.async_get_prices_for_date(next_date)
        result["next_day"] = _build_day_payload(next_date, next_prices)
        if next_date == tomorrow_date and next_prices:
            result["tomorrow_available"] = True

    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_TYPE_GET_PERIOD_SUMMARY,
        vol.Optional("end_date"): str,
        vol.Optional("days", default=DEFAULT_SUMMARY_DAYS): vol.All(
            int, vol.Range(min=1, max=MAX_SUMMARY_DAYS)
        ),
        vol.Optional("entry_id"): str,
        vol.Optional("price_area"): str,
    }
)
@websocket_api.async_response
async def ws_get_period_summary(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Hämtar sammanställd dygnsstatistik (min, medel, max) för en flerdagarsperiod.

    Args:
        hass: Home Assistant-instansen.
        connection: Aktiv WebSocket-anslutning från frontend.
        msg: Inkommande WebSocket-meddelande med slutdatum och antal dygn.
    """
    end_date = _parse_iso_date(msg.get("end_date"))
    if end_date is None:
        connection.send_error(
            msg["id"],
            "invalid_date",
            "Ogiltigt datumformat för end_date. Använd YYYY-MM-DD.",
        )
        return

    resolved = _resolve_coordinator(
        hass,
        entry_id=msg.get("entry_id"),
        price_area=msg.get("price_area"),
    )
    if resolved is None:
        connection.send_error(
            msg["id"],
            "not_configured",
            "Ingen aktiv konfiguration för Elpris Kvart hittades.",
        )
        return

    entry, coordinator = resolved
    days_count = int(msg.get("days", DEFAULT_SUMMARY_DAYS))
    # Bygg kronologisk datumlista från äldsta dygn fram till end_date
    dates_to_fetch = [
        end_date - timedelta(days=offset) for offset in range(days_count - 1, -1, -1)
    ]

    semaphore = asyncio.Semaphore(SUMMARY_CONCURRENCY_LIMIT)

    async def _fetch_summary_for_date(day_date: DateObject) -> dict[str, Any]:
        """Hämtar och sammanfattar ett enskilt dygn under semaforbegränsning."""
        async with semaphore:
            prices = await coordinator.async_get_prices_for_date(day_date)
            day_payload = _build_day_payload(day_date, prices)
            # Utelämna den fulla punktlistan i periodöversikten för minimal nätverkslast
            return {
                "date": day_payload["date"],
                "count": day_payload["count"],
                "min_sek": day_payload["min_sek"],
                "avg_sek": day_payload["avg_sek"],
                "max_sek": day_payload["max_sek"],
            }

    summaries = await asyncio.gather(
        *(_fetch_summary_for_date(day_date) for day_date in dates_to_fetch)
    )

    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "price_area": coordinator.price_area,
            "surcharge_ore": coordinator.get_surcharge_ore(),
            "vat_multiplier": VAT_MULTIPLIER,
            "end_date": end_date.isoformat(),
            "days": days_count,
            "days_summary": list(summaries),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_TYPE_GET_RANGE_PRICES,
        vol.Required("start_date"): str,
        vol.Required("end_date"): str,
        vol.Optional("entry_id"): str,
        vol.Optional("price_area"): str,
    }
)
@websocket_api.async_response
async def ws_get_range_prices(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Hämtar samtliga kvartspunkter över ett valt datumintervall (upp till 31 dygn) för period- och zoomvyn.

    Args:
        hass: Home Assistant-instansen.
        connection: Aktiv WebSocket-anslutning från frontend.
        msg: Inkommande WebSocket-meddelande med start_date och end_date.
    """
    raw_start = str(msg.get("start_date", "")).strip()
    raw_end = str(msg.get("end_date", "")).strip()
    if not raw_start or not raw_end:
        connection.send_error(
            msg["id"],
            "invalid_date",
            "Både start_date och end_date måste anges som YYYY-MM-DD.",
        )
        return

    start_date = _parse_iso_date(raw_start)
    end_date = _parse_iso_date(raw_end)
    if start_date is None or end_date is None:
        connection.send_error(
            msg["id"],
            "invalid_date",
            "Ogiltigt datumformat. Använd YYYY-MM-DD.",
        )
        return

    # Säkerställ kronologisk ordning om användaren råkat välja omvända datum
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    days_count = (end_date - start_date).days + 1
    if days_count > MAX_RANGE_DAYS:
        connection.send_error(
            msg["id"],
            "range_too_large",
            f"Välj en tidsperiod på högst {MAX_RANGE_DAYS} dygn.",
        )
        return

    resolved = _resolve_coordinator(
        hass,
        entry_id=msg.get("entry_id"),
        price_area=msg.get("price_area"),
    )
    if resolved is None:
        connection.send_error(
            msg["id"],
            "not_configured",
            "Ingen aktiv konfiguration för Elpris Kvart hittades.",
        )
        return

    entry, coordinator = resolved
    dates_in_range = [
        start_date + timedelta(days=offset) for offset in range(days_count)
    ]
    semaphore = asyncio.Semaphore(RANGE_CONCURRENCY_LIMIT)

    async def _fetch_day_points(
        day_date: DateObject,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Hämtar ett dygns råa prislista under semaforbegränsning."""
        async with semaphore:
            prices = await coordinator.async_get_prices_for_date(day_date)
            return day_date.isoformat(), prices

    per_day_results = await asyncio.gather(
        *(_fetch_day_points(day_date) for day_date in dates_in_range)
    )

    combined_points: list[dict[str, Any]] = []
    sek_values: list[float] = []

    for day_iso, day_raw_list in per_day_results:
        for item in day_raw_list:
            try:
                sek_val = float(item["SEK_per_kWh"])
                time_start = str(item["time_start"])
            except (KeyError, TypeError, ValueError):
                continue

            pt: dict[str, Any] = {
                "date": day_iso,
                "time_start": time_start,
                "sek_per_kwh": round(sek_val, SEK_STATS_PRECISION),
            }
            if item.get("time_end") is not None:
                pt["time_end"] = str(item["time_end"])
            combined_points.append(pt)
            sek_values.append(sek_val)

    min_sek: float | None = (
        round(min(sek_values), SEK_STATS_PRECISION) if sek_values else None
    )
    max_sek: float | None = (
        round(max(sek_values), SEK_STATS_PRECISION) if sek_values else None
    )
    avg_sek: float | None = (
        round(sum(sek_values) / len(sek_values), SEK_STATS_PRECISION)
        if sek_values
        else None
    )

    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "price_area": coordinator.price_area,
            "surcharge_ore": coordinator.get_surcharge_ore(),
            "vat_multiplier": VAT_MULTIPLIER,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "days_count": days_count,
            "count": len(combined_points),
            "min_sek": min_sek,
            "avg_sek": avg_sek,
            "max_sek": max_sek,
            "points": combined_points,
        },
    )


@callback
def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Registrerar samtliga WebSocket-kommandon för Elpris Kvart idempotent i Home Assistant.

    Args:
        hass: Home Assistant-instansen.
    """
    websocket_api.async_register_command(hass, ws_config_info)
    websocket_api.async_register_command(hass, ws_get_day_prices)
    websocket_api.async_register_command(hass, ws_get_period_summary)
    websocket_api.async_register_command(hass, ws_get_range_prices)
