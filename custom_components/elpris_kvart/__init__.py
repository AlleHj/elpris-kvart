# Version: 2026-12-06 - Historikcache (LRU), WebSocket- och frontend-registrering samt direkt uträkning av dygnsmedelpris
"""Huvudmodul för Home Assistant-integrationen Elpris Kvart."""

import asyncio
import logging
from collections import OrderedDict
from datetime import date as DateObject
from datetime import datetime as DateTimeObject
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import (
    API_BASE_URL,
    API_TIMEOUT_SECONDS,
    CONF_PRICE_AREA,
    CONF_SURCHARGE_ORE,
    DAILY_FETCH_HOUR,
    DEFAULT_PRICE_AREA,
    DEFAULT_SURCHARGE_ORE,
    DOMAIN,
    INTEGRATION_NAME,
    INTEGRATION_VERSION,
    MAX_HISTORY_CACHE_DAYS,
    NORMAL_UPDATE_INTERVAL_HOURS,
    PLATFORMS,
    RETRY_INTERVAL_MINUTES,
)
from .frontend import async_register_frontend
from .websocket import async_register_websocket_commands

_LOGGER = logging.getLogger(__name__)

# Integrationen konfigureras uteslutande via ConfigEntry i UI
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

DAILY_AVERAGE_ROUNDING_DECIMALS = 2

type ElprisKvartConfigEntry = ConfigEntry[ElprisDataUpdateCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: ElprisKvartConfigEntry) -> bool:
    """Konfigurerar och startar Elpris Kvart utifrån en ConfigEntry.

    Args:
        hass: Home Assistant-instansen.
        entry: Konfigurationsposten som ska laddas.

    Returns:
        True när koordinatorn, WebSocket-API:et, kortet och plattformarna har satts upp.
    """
    price_area = str(entry.data.get(CONF_PRICE_AREA, DEFAULT_PRICE_AREA))
    integration = await async_get_integration(hass, DOMAIN)
    sw_version = (
        str(integration.version)
        if integration.version is not None
        else INTEGRATION_VERSION
    )

    # Registrera WebSocket-kommandon och det inbyggda Lovelace-kortet idempotent
    async_register_websocket_commands(hass)
    await async_register_frontend(hass, sw_version)

    coordinator = ElprisDataUpdateCoordinator(
        hass, price_area, entry, sw_version=sw_version
    )
    await coordinator.async_config_entry_first_refresh()

    # Lagra koordinatorn typat i entry.runtime_data enligt HA 2026-standard
    entry.runtime_data = coordinator

    entry.async_on_unload(entry.add_update_listener(options_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def options_update_listener(
    hass: HomeAssistant, entry: ElprisKvartConfigEntry
) -> None:
    """Laddar om integrationen när användaren uppdaterar alternativ (t.ex. påslag).

    Args:
        hass: Home Assistant-instansen.
        entry: Konfigurationsposten vars alternativ har ändrats.
    """
    _LOGGER.debug(
        "Alternativ för %s har uppdaterats, laddar om integrationen.",
        entry.title,
    )
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: ElprisKvartConfigEntry
) -> bool:
    """Avladdar en konfigurationspost och dess plattformar.

    Args:
        hass: Home Assistant-instansen.
        entry: Konfigurationsposten som ska tas bort eller laddas om.

    Returns:
        True om samtliga plattformar kunde avladdas utan fel.
    """
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


class ElprisApi:
    """Asynkron API-klient för kommunikation med ElprisetJustNu."""

    def __init__(self, session: aiohttp.ClientSession, price_area: str) -> None:
        """Initierar API-klienten med delad HTTP-session och valt elområde.

        Args:
            session: Home Assistants delade aiohttp-klientsession.
            price_area: Valt svenskt elområde (SE1, SE2, SE3 eller SE4).
        """
        self._session = session
        self._price_area = price_area

    async def get_prices(self, target_date: DateObject) -> list[dict[str, Any]] | None:
        """Hämtar elpriser för ett specifikt datum och elområde från API:et.

        Args:
            target_date: Datumet som elpriser ska hämtas för.

        Returns:
            En lista med råa prisposter om anropet lyckas, eller None vid 404/fel.
        """
        year = target_date.year
        month_day_str = target_date.strftime("%m-%d")
        api_url = f"{API_BASE_URL}/{year}/{month_day_str}_{self._price_area}.json"
        _LOGGER.debug("Begär elpriser från: %s", api_url)

        request_timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)

        try:
            async with self._session.get(api_url, timeout=request_timeout) as response:
                if response.status == 404:
                    _LOGGER.info(
                        "Priser hittades inte (404) för %s i elområde %s.",
                        target_date,
                        self._price_area,
                    )
                    return None
                response.raise_for_status()
                data = await response.json()
                if not isinstance(data, list):
                    _LOGGER.warning(
                        "Oväntat svar från %s för %s (förväntade lista, fick %s).",
                        api_url,
                        target_date,
                        type(data).__name__,
                    )
                    return None
                _LOGGER.debug(
                    "Hämtade %d prispunkter för %s.",
                    len(data),
                    target_date,
                )
                return data
        except TimeoutError:
            _LOGGER.warning(
                "Timeout vid hämtning av priser för %s från %s.",
                target_date,
                api_url,
            )
        except (aiohttp.ClientError, ValueError, TypeError, OSError) as err:
            _LOGGER.error(
                "Fel vid hämtning av priser för %s från %s: %s",
                target_date,
                api_url,
                err,
            )
        return None


class ElprisDataUpdateCoordinator(
    DataUpdateCoordinator[dict[DateObject, list[dict[str, Any]]]]
):
    """Koordinator som hanterar hämtning, validering, snittberäkning och historikcachning."""

    def __init__(
        self,
        hass: HomeAssistant,
        price_area: str,
        entry: ConfigEntry[Any],
        sw_version: str = INTEGRATION_VERSION,
    ) -> None:
        """Initierar datakoordinatorn för det valda elområdet.

        Args:
            hass: Home Assistant-instansen.
            price_area: Valt svenskt elområde (SE1–SE4).
            entry: Konfigurationsposten som äger koordinatorn.
            sw_version: Integrationens versionssträng för DeviceInfo.
        """
        self.api = ElprisApi(async_get_clientsession(hass), price_area)
        self.price_area = price_area
        self.sw_version: str = sw_version
        self._entry = entry

        self.all_prices: dict[DateObject, list[dict[str, Any]]] = {}
        self.daily_average_ore: dict[DateObject, float] = {}
        self.history_cache: OrderedDict[DateObject, list[dict[str, Any]]] = (
            OrderedDict()
        )
        self._history_locks: dict[DateObject, asyncio.Lock] = {}
        self.tomorrow_prices_successfully_fetched_for_date: DateObject | None = None
        self.last_api_call_timestamp: DateTimeObject | None = None

        self._current_update_interval = timedelta(hours=NORMAL_UPDATE_INTERVAL_HOURS)

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{INTEGRATION_NAME} ({self.price_area})",
            update_interval=self._current_update_interval,
        )

    def get_surcharge_ore(self) -> float:
        """Returnerar konfigurerat elpåslag i öre/kWh exklusive moms.

        Returns:
            Påslaget som flyttal, eller DEFAULT_SURCHARGE_ORE vid ogiltigt värde.
        """
        raw_val = self._entry.options.get(
            CONF_SURCHARGE_ORE,
            self._entry.data.get(CONF_SURCHARGE_ORE, DEFAULT_SURCHARGE_ORE),
        )
        try:
            return float(raw_val)
        except (TypeError, ValueError):
            return DEFAULT_SURCHARGE_ORE

    def _store_in_history_cache(
        self, target_date: DateObject, validated_prices: list[dict[str, Any]]
    ) -> None:
        """Lagrar en validerad dygnsprislista i LRU-cachen och trimmar äldsta poster vid behov.

        Args:
            target_date: Datumet som prislistan avser.
            validated_prices: Validerad och kronologiskt sorterad prislista.
        """
        if not validated_prices:
            return
        self.history_cache[target_date] = validated_prices
        self.history_cache.move_to_end(target_date)
        while len(self.history_cache) > MAX_HISTORY_CACHE_DAYS:
            oldest_date, _ = self.history_cache.popitem(last=False)
            self._history_locks.pop(oldest_date, None)

    async def async_get_prices_for_date(
        self, target_date: DateObject
    ) -> list[dict[str, Any]]:
        """Hämtar validerade kvartspriser för valfritt datum (ur minnescache eller on-demand från API).

        Args:
            target_date: Datumet (historiskt, idag eller imorgon) som efterfrågas av dashboard-kortet.

        Returns:
            En sorterad lista med prisposter i SEK/kWh, eller en tom lista om priser saknas.
        """
        active_prices = self.all_prices.get(target_date)
        if active_prices:
            self._store_in_history_cache(target_date, active_prices)
            return active_prices

        cached_prices = self.history_cache.get(target_date)
        if cached_prices:
            self.history_cache.move_to_end(target_date)
            return cached_prices

        now_local = dt_util.now()
        today_date = now_local.date()
        tomorrow_date = today_date + timedelta(days=1)

        # Framtida datum bortom morgondagen (eller morgondagen före kl. 14:00) finns ej publicerade
        if target_date > tomorrow_date:
            return []
        if target_date == tomorrow_date and now_local.hour < DAILY_FETCH_HOUR:
            return []

        date_lock = self._history_locks.setdefault(target_date, asyncio.Lock())
        async with date_lock:
            # Dubbelkolla cachen efter att låset har erhållits
            cached_after_lock = self.history_cache.get(target_date)
            if cached_after_lock:
                self.history_cache.move_to_end(target_date)
                return cached_after_lock

            raw_prices = await self.api.get_prices(target_date)
            if not raw_prices:
                return []

            validated = self._parse_and_validate_prices(raw_prices, target_date)
            if validated:
                self._store_in_history_cache(target_date, validated)
                if target_date in (today_date, tomorrow_date):
                    self.all_prices[target_date] = validated
                    self._update_cached_daily_average(target_date)
            return validated

    @staticmethod
    def calculate_average_ore(prices_list: list[dict[str, Any]]) -> float | None:
        """Beräknar dygnets medelspotpris i öre/kWh exklusive moms utifrån prislistan.

        Args:
            prices_list: Validerad lista med prisposter innehållande SEK_per_kWh.

        Returns:
            Snittpriset i öre/kWh avrundat till 2 decimaler, eller None om giltiga värden saknas.
        """
        if not prices_list:
            return None

        valid_ore_values: list[float] = []
        for item in prices_list:
            try:
                valid_ore_values.append(float(item["SEK_per_kWh"]) * 100.0)
            except (KeyError, TypeError, ValueError):
                continue

        if not valid_ore_values:
            return None

        return round(
            sum(valid_ore_values) / len(valid_ore_values),
            DAILY_AVERAGE_ROUNDING_DECIMALS,
        )

    def _update_cached_daily_average(self, target_date: DateObject) -> None:
        """Beräknar och sparar dygnssnittet i öre/kWh direkt för angivet datum.

        Args:
            target_date: Datumet vars dygnsmedelpris ska uppdateras i cachen.
        """
        avg_ore = self.calculate_average_ore(self.all_prices.get(target_date, []))
        if avg_ore is not None:
            self.daily_average_ore[target_date] = avg_ore
        else:
            self.daily_average_ore.pop(target_date, None)

    def _parse_and_validate_prices(
        self,
        raw_prices_list: list[dict[str, Any]],
        expected_date: DateObject,
    ) -> list[dict[str, Any]]:
        """Tolkar och validerar råa prisposter samt sorterar dem kronologiskt.

        Args:
            raw_prices_list: Rå prislista från API:et.
            expected_date: Förväntat lokalt datum för prisposterna.

        Returns:
            En kronologiskt sorterad lista med validerade prisuppslagsverk.
        """
        if not isinstance(raw_prices_list, list):
            _LOGGER.warning(
                "Förväntade en prislista för %s, fick %s.",
                expected_date,
                type(raw_prices_list).__name__,
            )
            return []

        # Samla tupler med (tolkad starttid, validerad post) för typsäker sortering
        parsed_entries: list[tuple[DateTimeObject, dict[str, Any]]] = []
        default_tz = dt_util.get_default_time_zone()

        for item in raw_prices_list:
            try:
                price_value_sek = float(item["SEK_per_kWh"])
                time_start_str = str(item["time_start"])
                time_end_str = item.get("time_end")

                time_start_dt = dt_util.parse_datetime(time_start_str)
                if time_start_dt is None:
                    raise ValueError(f"Kunde inte tolka time_start: {time_start_str}")

                # Säkerställ att posten tillhör begärt dygn i Home Assistants tidszon
                if time_start_dt.astimezone(default_tz).date() != expected_date:
                    _LOGGER.warning(
                        "Prispost för datum %s hittades i data begärd för %s. Hoppar över.",
                        time_start_dt.date(),
                        expected_date,
                    )
                    continue

                entry_to_add: dict[str, Any] = {
                    "time_start": time_start_str,
                    "SEK_per_kWh": price_value_sek,
                }
                if time_end_str:
                    entry_to_add["time_end"] = str(time_end_str)

                parsed_entries.append((time_start_dt, entry_to_add))

            except (KeyError, ValueError, TypeError) as err:
                _LOGGER.warning(
                    "Hoppar över ogiltig prispost för %s: %s. Fel: %s",
                    expected_date,
                    item,
                    err,
                )
                continue

        parsed_entries.sort(key=lambda pair: pair[0])
        return [entry for _, entry in parsed_entries]

    async def _async_update_data(self) -> dict[DateObject, list[dict[str, Any]]]:
        """Hämtar elpriser för idag och imorgon, beräknar dygnsmedelpris direkt och städar gammal data.

        Returns:
            Ett uppslagsverk med datum som nyckel och sorterade prislistor som värde.
        """
        _LOGGER.debug(
            "Koordinatoruppdatering startad för elområde %s.", self.price_area
        )

        now_local = dt_util.now()
        today_local_date = now_local.date()
        tomorrow_local_date = today_local_date + timedelta(days=1)
        normal_interval = timedelta(hours=NORMAL_UPDATE_INTERVAL_HOURS)
        retry_interval = timedelta(minutes=RETRY_INTERVAL_MINUTES)

        # Hämta dagens priser om de ännu inte finns i cache och räkna ut snittet direkt
        if (
            today_local_date not in self.all_prices
            or not self.all_prices[today_local_date]
        ):
            _LOGGER.info("Hämtar dagens elpriser för %s.", today_local_date)
            prices_today_raw = await self.api.get_prices(today_local_date)
            if prices_today_raw:
                validated_today = self._parse_and_validate_prices(
                    prices_today_raw, today_local_date
                )
                self.all_prices[today_local_date] = validated_today
                self._store_in_history_cache(today_local_date, validated_today)
                self._update_cached_daily_average(today_local_date)
            else:
                _LOGGER.warning(
                    "Kunde inte hämta dagens elpriser för %s.", today_local_date
                )

        # Efter kl. 14:00 publiceras morgondagens priser – försök hämta vid behov
        time_to_fetch_tomorrow = now_local.hour >= DAILY_FETCH_HOUR
        tomorrow_prices_needed = (
            self.tomorrow_prices_successfully_fetched_for_date != tomorrow_local_date
        )

        if time_to_fetch_tomorrow and tomorrow_prices_needed:
            _LOGGER.info(
                "Försöker hämta morgondagens elpriser för %s (aktuell tid: %s).",
                tomorrow_local_date,
                now_local.strftime("%H:%M"),
            )
            prices_tomorrow_raw = await self.api.get_prices(tomorrow_local_date)
            if prices_tomorrow_raw:
                validated_tomorrow = self._parse_and_validate_prices(
                    prices_tomorrow_raw, tomorrow_local_date
                )
                self.all_prices[tomorrow_local_date] = validated_tomorrow
                self._store_in_history_cache(tomorrow_local_date, validated_tomorrow)
                self._update_cached_daily_average(tomorrow_local_date)
                self.tomorrow_prices_successfully_fetched_for_date = tomorrow_local_date
                _LOGGER.info(
                    "Hämtade %d prisposter för imorgon (%s).",
                    len(self.all_prices[tomorrow_local_date]),
                    tomorrow_local_date,
                )
                if self.update_interval != normal_interval:
                    _LOGGER.debug(
                        "Morgondagens priser hämtade, återställer uppdateringsintervall."
                    )
                    self.update_interval = normal_interval
            else:
                _LOGGER.warning(
                    "Misslyckades att hämta morgondagens priser för %s, försöker igen.",
                    tomorrow_local_date,
                )
                if self.update_interval != retry_interval:
                    _LOGGER.debug(
                        "Sätter kortare uppdateringsintervall (%d min) för nytt försök.",
                        RETRY_INTERVAL_MINUTES,
                    )
                    self.update_interval = retry_interval
        elif (
            not time_to_fetch_tomorrow
            and self.tomorrow_prices_successfully_fetched_for_date
            == tomorrow_local_date
            and self.update_interval != normal_interval
        ):
            _LOGGER.debug(
                "Morgondagens priser finns redan tillgängliga, behåller normalt intervall."
            )
            self.update_interval = normal_interval

        # Nollställ flaggan efter midnatt så att den nya morgondagens priser hämtas kl. 14
        if (
            now_local.hour < DAILY_FETCH_HOUR
            and self.tomorrow_prices_successfully_fetched_for_date == today_local_date
        ):
            _LOGGER.info(
                "Nytt dygn före kl. %02d:00 – nollställer status för morgondagens priser.",
                DAILY_FETCH_HOUR,
            )
            self.tomorrow_prices_successfully_fetched_for_date = None
            if self.update_interval != normal_interval:
                self.update_interval = normal_interval

        # Rensa bort aktiv sensordata och snittpriser äldre än i förrgår
        day_before_yesterday = today_local_date - timedelta(days=2)
        keys_to_delete = [
            date_key for date_key in self.all_prices if date_key < day_before_yesterday
        ]
        if keys_to_delete:
            _LOGGER.debug("Rensar gammal prisdata för datum: %s", keys_to_delete)
            for key_to_delete in keys_to_delete:
                self.all_prices.pop(key_to_delete, None)
                self.daily_average_ore.pop(key_to_delete, None)

        # Säkerställ att dygnssnitt finns beräknat för samtliga kvarvarande datum i cachen
        for cached_date in list(self.all_prices):
            self._update_cached_daily_average(cached_date)

        if not self.all_prices.get(today_local_date):
            _LOGGER.warning(
                "Ingen prisdata tillgänglig för idag (%s) efter uppdatering.",
                today_local_date,
            )

        self.last_api_call_timestamp = dt_util.utcnow()
        return self.all_prices
