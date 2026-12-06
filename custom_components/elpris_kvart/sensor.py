# Version: 2026-12-06 - Tillagt 6 sensorer inkl. 25 % moms samt sensor för dagens snittpris i öre/kWh (totalt 13 entiteter)
"""Sensorplattform för Home Assistant-integrationen Elpris Kvart."""

import logging
from datetime import datetime as DateTime
from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import ElprisDataUpdateCoordinator, ElprisKvartConfigEntry
from .const import (
    ATTR_LAST_API_UPDATE,
    ATTR_MAX_PRICE_TODAY_ORE,
    ATTR_MAX_PRICE_TODAY_SEK,
    ATTR_MAX_PRICE_TOMORROW_ORE,
    ATTR_MAX_PRICE_TOMORROW_SEK,
    ATTR_MIN_PRICE_TODAY_ORE,
    ATTR_MIN_PRICE_TODAY_SEK,
    ATTR_MIN_PRICE_TOMORROW_ORE,
    ATTR_MIN_PRICE_TOMORROW_SEK,
    ATTR_PRICE_AREA,
    ATTR_PRICE_POINTS_TODAY,
    ATTR_RAW_TODAY,
    ATTR_SPOT_PRICE_ORE_ON_SURCHARGE_SENSOR,
    ATTR_SPOT_PRICE_SEK_ON_SURCHARGE_SENSOR,
    ATTR_SURCHARGE_APPLIED_ORE_ON_SURCHARGE_SENSOR,
    ATTR_SURCHARGE_APPLIED_SEK_ON_SURCHARGE_SENSOR,
    ATTR_TOMORROW_AVERAGE_ORE,
    ATTR_TOMORROW_PRICES_ORE,
    ATTR_TOMORROW_PRICES_SEK,
    CONF_PRICE_AREA,
    CONF_SURCHARGE_ORE,
    DEFAULT_PRICE_AREA,
    DEFAULT_SURCHARGE_ORE,
    DOMAIN,
    ICON_CURRENCY_SEK,
    ICON_DAILY_AVERAGE,
    ICON_SURCHARGE_DISPLAY,
    INTEGRATION_NAME,
    INTEGRATION_VERSION,
    MANUFACTURER,
    MODEL,
    VAT_MULTIPLIER,
)

_LOGGER = logging.getLogger(__name__)

SEK_ROUNDING_DECIMALS = 4
ORE_ROUNDING_DECIMALS = 2
PARALLEL_UPDATES = 0


def _build_device_info(
    entry_id: str,
    price_area: str,
    sw_version: str = INTEGRATION_VERSION,
) -> DeviceInfo:
    """Bygger ett strikt typat DeviceInfo-objekt för integrationens tjänsteenhet.

    Args:
        entry_id: Konfigurationspostens unika entry_id.
        price_area: Aktuellt elområde (SE1–SE4).
        sw_version: Integrationens versionssträng (str).

    Returns:
        Ett DeviceInfo-uppslagsverk där alla textfält inklusive sw_version är str.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name=f"{INTEGRATION_NAME} ({price_area})",
        manufacturer=MANUFACTURER,
        model=f"{MODEL} ({price_area})",
        entry_type=DeviceEntryType.SERVICE,
        sw_version=sw_version,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ElprisKvartConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sätter upp samtliga 13 sensorentiteter för en konfigurationspost.

    Args:
        hass: Home Assistant-instansen.
        entry: Typad konfigurationspost med ElprisDataUpdateCoordinator i runtime_data.
        async_add_entities: Callback för att registrera sensorentiteterna i Home Assistant.
    """
    coordinator = entry.runtime_data
    price_area = str(entry.data.get(CONF_PRICE_AREA, DEFAULT_PRICE_AREA))
    sw_version = coordinator.sw_version

    sensors_to_add: list[SensorEntity] = [
        # Befintliga 6 sensorer exklusive moms
        ElprisSpotSensorOre(coordinator, entry, price_area),
        ElprisInklusivePaslagSensorOre(coordinator, entry, price_area),
        ElprisSpotSensorSEK(coordinator, entry, price_area),
        ElprisInklusivePaslagSensorSEK(coordinator, entry, price_area),
        SurchargeOreSensor(entry, price_area, sw_version),
        SurchargeSEKSensor(entry, price_area, sw_version),
        # Nya 6 sensorer inklusive 25 % moms
        ElprisSpotVatSensorOre(coordinator, entry, price_area),
        ElprisInklusivePaslagVatSensorOre(coordinator, entry, price_area),
        ElprisSpotVatSensorSEK(coordinator, entry, price_area),
        ElprisInklusivePaslagVatSensorSEK(coordinator, entry, price_area),
        SurchargeVatOreSensor(entry, price_area, sw_version),
        SurchargeVatSEKSensor(entry, price_area, sw_version),
        # Ny sensor för dagens snittpris (exkl. moms i öre/kWh)
        ElprisDailyAverageSensorOre(coordinator, entry, price_area),
    ]
    async_add_entities(sensors_to_add)
    _LOGGER.debug(
        "Lade till %d sensorentiteter för %s (%s).",
        len(sensors_to_add),
        INTEGRATION_NAME,
        price_area,
    )


class BaseElprisSensor(CoordinatorEntity[ElprisDataUpdateCoordinator], SensorEntity):
    """Abstrakt basklass för samtliga kvartsuppdaterade elprissensorer."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
        price_multiplier: float = 1.0,
    ) -> None:
        """Initierar bassensorn och kopplar den till koordinatorn och enheten.

        Args:
            coordinator: Datakoordinatorn som tillhandahåller prislistor.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            price_multiplier: Faktor för moms (1.0 exkl. moms, 1.25 inkl. 25 % moms).
        """
        super().__init__(coordinator)
        self._entry = entry
        self._price_area = price_area
        self._price_multiplier = price_multiplier
        self._unsub_timer: CALLBACK_TYPE | None = None
        self._raw_current_spot_price_sek: float | None = None
        self._attr_device_info = _build_device_info(
            entry.entry_id, price_area, coordinator.sw_version
        )

    async def async_added_to_hass(self) -> None:
        """Körs när entiteten läggs till i Home Assistant och startar kvartstimern."""
        await super().async_added_to_hass()
        _LOGGER.debug("Sensorn %s har lagts till i Home Assistant.", self.entity_id)
        self._update_internal_data(write_state=True)
        self._schedule_next_price_update()

    async def async_will_remove_from_hass(self) -> None:
        """Avregistrerar kvartstimern när entiteten tas bort för att förhindra minnesläckor."""
        if self._unsub_timer is not None:
            self._unsub_timer()
            self._unsub_timer = None
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Uppdaterar sensorns beräknade värde när koordinatorn levererar ny prisdata."""
        if self.coordinator.last_update_success:
            self._calculate_raw_current_spot_price_sek()
        else:
            self._raw_current_spot_price_sek = None
        self._update_sensor_specific_data()
        super()._handle_coordinator_update()

    @callback
    def _update_internal_data(self, write_state: bool = False) -> None:
        """Beräknar aktuellt kvartspris och uppdaterar sensorns specifika tillstånd/attribut.

        Args:
            write_state: Om True skrivs det uppdaterade tillståndet direkt till Home Assistant.
        """
        self._calculate_raw_current_spot_price_sek()
        self._update_sensor_specific_data()
        if write_state and self.hass:
            self.async_write_ha_state()

    def _calculate_raw_current_spot_price_sek(self) -> None:
        """Slår upp rått spotpris i SEK/kWh för innevarande kvart (00, 15, 30, 45)."""
        raw_price: float | None = None
        if self.coordinator.data:
            now = dt_util.now()
            prices_for_today_list = self.coordinator.data.get(now.date(), [])
            if prices_for_today_list:
                # Runda ned aktuell minut till närmaste kvart (00, 15, 30 eller 45)
                quarter_minute = (now.minute // 15) * 15
                current_quarter_start_local = now.replace(
                    minute=quarter_minute, second=0, microsecond=0
                )

                for price_info in prices_for_today_list:
                    try:
                        time_start_dt_local = dt_util.parse_datetime(
                            str(price_info["time_start"])
                        )
                        if time_start_dt_local == current_quarter_start_local:
                            raw_price = float(price_info["SEK_per_kWh"])
                            break
                    except (TypeError, ValueError, KeyError):
                        continue
        self._raw_current_spot_price_sek = raw_price

    def _update_sensor_specific_data(self) -> None:
        """Uppdaterar subklassens native_value och extra_state_attributes."""
        raise NotImplementedError

    @callback
    def _schedule_next_price_update(self) -> None:
        """Schemalägger nästa tillståndsuppdatering vid kommande kvartsskifte."""
        if self._unsub_timer is not None:
            self._unsub_timer()
            self._unsub_timer = None

        now = dt_util.now()
        quarter_minute = (now.minute // 15) * 15
        current_quarter_start = now.replace(
            minute=quarter_minute, second=0, microsecond=0
        )

        # Nästa uppdatering infaller 15 minuter efter nuvarande kvarts starttid
        next_update_time = current_quarter_start + timedelta(minutes=15)

        # Säkerhetsmarginal om anropet sker exakt på gränsen
        if next_update_time <= now:
            next_update_time += timedelta(minutes=15)

        self._unsub_timer = async_track_point_in_time(
            self.hass, self._async_price_update_callback, next_update_time
        )

    @callback
    def _async_price_update_callback(self, now_triggered: DateTime) -> None:
        """Callback som körs vid varje kvartsskifte och schemalägger nästa kvart.

        Args:
            now_triggered: Tidpunkten då Home Assistants timer utlöstes.
        """
        self._update_internal_data(write_state=True)
        self._schedule_next_price_update()

    def _format_raw_price_list_sek(
        self, raw_price_data_list: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Formaterar prislistan i SEK/kWh (skalad med momsfaktor vid behov).

        Args:
            raw_price_data_list: Lista med råa prisposter från koordinatorn.

        Returns:
            Formaterad lista med SEK_per_kWh och tidsstämplar.
        """
        if not raw_price_data_list:
            return []
        formatted_prices: list[dict[str, Any]] = []
        for item in raw_price_data_list:
            try:
                sek_price = round(
                    float(item["SEK_per_kWh"]) * self._price_multiplier,
                    SEK_ROUNDING_DECIMALS,
                )
                formatted_item: dict[str, Any] = {
                    "SEK_per_kWh": sek_price,
                    "time_start": item["time_start"],
                }
                if item.get("time_end") is not None:
                    formatted_item["time_end"] = item["time_end"]
                formatted_prices.append(formatted_item)
            except (KeyError, TypeError, ValueError):
                continue
        return formatted_prices

    def _format_raw_price_list_ore(
        self, raw_price_data_list: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Formaterar prislistan omräknad till öre/kWh (skalad med momsfaktor vid behov).

        Args:
            raw_price_data_list: Lista med råa prisposter från koordinatorn.

        Returns:
            Formaterad lista med ore_per_kWh och tidsstämplar.
        """
        if not raw_price_data_list:
            return []
        formatted_prices: list[dict[str, Any]] = []
        for item in raw_price_data_list:
            try:
                ore_price = round(
                    float(item["SEK_per_kWh"]) * 100.0 * self._price_multiplier,
                    ORE_ROUNDING_DECIMALS,
                )
                formatted_item: dict[str, Any] = {
                    "ore_per_kWh": ore_price,
                    "time_start": item["time_start"],
                }
                if item.get("time_end") is not None:
                    formatted_item["time_end"] = item["time_end"]
                formatted_prices.append(formatted_item)
            except (KeyError, TypeError, ValueError):
                continue
        return formatted_prices

    def _format_raw_price_list_with_surcharge_ore(
        self, raw_price_data_list: list[dict[str, Any]], surcharge_ore: float
    ) -> list[dict[str, Any]]:
        """Formaterar prislistan i öre/kWh inklusive påslag och eventuell moms på hela beloppet.

        Args:
            raw_price_data_list: Lista med råa prisposter från koordinatorn.
            surcharge_ore: Konfigurerat elpåslag i öre/kWh (exkl. moms).

        Returns:
            Formaterad lista med totalpris i ore_per_kWh och tidsstämplar.
        """
        if not raw_price_data_list:
            return []
        formatted_prices: list[dict[str, Any]] = []
        for item in raw_price_data_list:
            try:
                spot_ore = float(item["SEK_per_kWh"]) * 100.0
                total_ore = round(
                    (spot_ore + surcharge_ore) * self._price_multiplier,
                    ORE_ROUNDING_DECIMALS,
                )
                formatted_item: dict[str, Any] = {
                    "ore_per_kWh": total_ore,
                    "time_start": item["time_start"],
                }
                if item.get("time_end") is not None:
                    formatted_item["time_end"] = item["time_end"]
                formatted_prices.append(formatted_item)
            except (KeyError, TypeError, ValueError):
                continue
        return formatted_prices

    def _format_raw_price_list_with_surcharge_sek(
        self, raw_price_data_list: list[dict[str, Any]], surcharge_sek: float
    ) -> list[dict[str, Any]]:
        """Formaterar prislistan i SEK/kWh inklusive påslag och eventuell moms på hela beloppet.

        Args:
            raw_price_data_list: Lista med råa prisposter från koordinatorn.
            surcharge_sek: Konfigurerat elpåslag i SEK/kWh (exkl. moms).

        Returns:
            Formaterad lista med totalpris i SEK_per_kWh och tidsstämplar.
        """
        if not raw_price_data_list:
            return []
        formatted_prices: list[dict[str, Any]] = []
        for item in raw_price_data_list:
            try:
                spot_sek = float(item["SEK_per_kWh"])
                total_sek = round(
                    (spot_sek + surcharge_sek) * self._price_multiplier,
                    SEK_ROUNDING_DECIMALS,
                )
                formatted_item: dict[str, Any] = {
                    "SEK_per_kWh": total_sek,
                    "time_start": item["time_start"],
                }
                if item.get("time_end") is not None:
                    formatted_item["time_end"] = item["time_end"]
                formatted_prices.append(formatted_item)
            except (KeyError, TypeError, ValueError):
                continue
        return formatted_prices

    def _get_surcharge_ore_from_config(self) -> float:
        """Hämtar konfigurerat elpåslag i öre/kWh från options eller grundkonfiguration.

        Returns:
            Påslaget som flyttal, eller DEFAULT_SURCHARGE_ORE vid ogiltigt värde.
        """
        surcharge_val = self._entry.options.get(
            CONF_SURCHARGE_ORE,
            self._entry.data.get(CONF_SURCHARGE_ORE, DEFAULT_SURCHARGE_ORE),
        )
        try:
            return float(surcharge_val)
        except (ValueError, TypeError):
            return DEFAULT_SURCHARGE_ORE


class ElprisSpotSensorOre(BaseElprisSensor):
    """Sensor som visar aktuellt spotpris exkl. moms i öre/kWh samt dagens/morgondagens min och max."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
        *,
        include_vat: bool = False,
    ) -> None:
        """Initierar spotprissensorn i öre/kWh (exkl. eller inkl. moms).

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            include_vat: Om True multipliceras alla priser med 1.25 (inkl. 25 % moms).
        """
        multiplier = VAT_MULTIPLIER if include_vat else 1.0
        super().__init__(coordinator, entry, price_area, price_multiplier=multiplier)
        if include_vat:
            self._attr_name = "Spotpris inkl. moms i öre/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_ore_spot_vat"
        else:
            self._attr_name = "Spotpris i öre/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_ore_spot"
        self._attr_unique_id = f"{entry.entry_id}_{object_id_part}"
        self._attr_native_unit_of_measurement = "öre/kWh"
        self._attr_suggested_display_precision = ORE_ROUNDING_DECIMALS
        self._attr_icon = ICON_CURRENCY_SEK

    def _update_sensor_specific_data(self) -> None:
        """Beräknar aktuellt spotpris i öre/kWh samt statistikattribut för idag och imorgon."""
        if self._raw_current_spot_price_sek is not None:
            self._attr_native_value = round(
                self._raw_current_spot_price_sek * 100.0 * self._price_multiplier,
                ORE_ROUNDING_DECIMALS,
            )
        else:
            self._attr_native_value = None

        attrs: dict[str, Any] = {ATTR_PRICE_AREA: self._price_area}
        if (
            self.coordinator.last_update_success
            and self.coordinator.last_api_call_timestamp
        ):
            attrs[ATTR_LAST_API_UPDATE] = dt_util.as_local(
                self.coordinator.last_api_call_timestamp
            ).isoformat()

        if self.coordinator.data:
            today_date = dt_util.now().date()
            today_prices_raw = self.coordinator.data.get(today_date, [])
            raw_today_ore = self._format_raw_price_list_ore(today_prices_raw)
            attrs[ATTR_RAW_TODAY] = raw_today_ore
            if raw_today_ore:
                ore_values = [
                    float(p["ore_per_kWh"]) for p in raw_today_ore if "ore_per_kWh" in p
                ]
                if ore_values:
                    attrs[ATTR_MIN_PRICE_TODAY_ORE] = min(ore_values)
                    attrs[ATTR_MAX_PRICE_TODAY_ORE] = max(ore_values)

            tomorrow_prices_raw = self.coordinator.data.get(
                today_date + timedelta(days=1), []
            )
            raw_tomorrow_ore = self._format_raw_price_list_ore(tomorrow_prices_raw)
            attrs[ATTR_TOMORROW_PRICES_ORE] = raw_tomorrow_ore
            if raw_tomorrow_ore:
                tomorrow_ore_values = [
                    float(p["ore_per_kWh"])
                    for p in raw_tomorrow_ore
                    if "ore_per_kWh" in p
                ]
                if tomorrow_ore_values:
                    attrs[ATTR_MIN_PRICE_TOMORROW_ORE] = min(tomorrow_ore_values)
                    attrs[ATTR_MAX_PRICE_TOMORROW_ORE] = max(tomorrow_ore_values)

        self._attr_extra_state_attributes = attrs


class ElprisSpotVatSensorOre(ElprisSpotSensorOre):
    """Sensor som visar aktuellt spotpris inkl. 25 % moms i öre/kWh."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
    ) -> None:
        """Initierar spotprissensorn inkl. moms i öre/kWh.

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
        """
        super().__init__(coordinator, entry, price_area, include_vat=True)


class ElprisInklusivePaslagSensorOre(BaseElprisSensor):
    """Sensor som visar totalpris (spotpris + påslag) i öre/kWh."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
        *,
        include_vat: bool = False,
    ) -> None:
        """Initierar totalprissensorn i öre/kWh (exkl. eller inkl. moms).

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            include_vat: Om True beräknas (spotpris + påslag) × 1,25 inkl. moms.
        """
        multiplier = VAT_MULTIPLIER if include_vat else 1.0
        super().__init__(coordinator, entry, price_area, price_multiplier=multiplier)
        if include_vat:
            self._attr_name = "Spotpris + påslag inkl. moms i öre/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_ore_total_vat"
        else:
            self._attr_name = "Spotpris + påslag i öre/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_ore_total"
        self._attr_unique_id = f"{entry.entry_id}_{object_id_part}"
        self._attr_native_unit_of_measurement = "öre/kWh"
        self._attr_suggested_display_precision = ORE_ROUNDING_DECIMALS
        self._attr_icon = ICON_CURRENCY_SEK

    def _update_sensor_specific_data(self) -> None:
        """Beräknar aktuellt totalpris i öre/kWh (med eventuell moms på hela beloppet) och attribut."""
        surcharge_ore_base = self._get_surcharge_ore_from_config()
        surcharge_ore_effective = round(
            surcharge_ore_base * self._price_multiplier, ORE_ROUNDING_DECIMALS
        )
        spot_ore_effective: float | None = None

        if self._raw_current_spot_price_sek is not None:
            spot_ore_base = round(
                self._raw_current_spot_price_sek * 100.0, ORE_ROUNDING_DECIMALS
            )
            spot_ore_effective = round(
                self._raw_current_spot_price_sek * 100.0 * self._price_multiplier,
                ORE_ROUNDING_DECIMALS,
            )
            # Vid inkl. moms multipliceras hela beloppet (spotpris + påslag) med 1.25
            self._attr_native_value = round(
                (spot_ore_base + surcharge_ore_base) * self._price_multiplier,
                ORE_ROUNDING_DECIMALS,
            )
        else:
            self._attr_native_value = None

        attrs: dict[str, Any] = {
            ATTR_PRICE_AREA: self._price_area,
            ATTR_SPOT_PRICE_ORE_ON_SURCHARGE_SENSOR: spot_ore_effective,
            ATTR_SURCHARGE_APPLIED_ORE_ON_SURCHARGE_SENSOR: surcharge_ore_effective,
        }
        if (
            self.coordinator.last_update_success
            and self.coordinator.last_api_call_timestamp
        ):
            attrs[ATTR_LAST_API_UPDATE] = dt_util.as_local(
                self.coordinator.last_api_call_timestamp
            ).isoformat()

        if self.coordinator.data:
            today_prices_raw = self.coordinator.data.get(dt_util.now().date(), [])
            attrs[ATTR_RAW_TODAY] = self._format_raw_price_list_with_surcharge_ore(
                today_prices_raw, surcharge_ore_base
            )

        self._attr_extra_state_attributes = attrs


class ElprisInklusivePaslagVatSensorOre(ElprisInklusivePaslagSensorOre):
    """Sensor som visar totalpris (spotpris + påslag) inkl. 25 % moms i öre/kWh."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
    ) -> None:
        """Initierar totalprissensorn inkl. moms i öre/kWh.

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
        """
        super().__init__(coordinator, entry, price_area, include_vat=True)


class ElprisSpotSensorSEK(BaseElprisSensor):
    """Sensor som visar aktuellt spotpris i SEK/kWh samt dagens/morgondagens min och max."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
        *,
        include_vat: bool = False,
    ) -> None:
        """Initierar spotprissensorn i SEK/kWh (exkl. eller inkl. moms).

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            include_vat: Om True multipliceras alla priser med 1.25 (inkl. 25 % moms).
        """
        multiplier = VAT_MULTIPLIER if include_vat else 1.0
        super().__init__(coordinator, entry, price_area, price_multiplier=multiplier)
        if include_vat:
            self._attr_name = "Spotpris inkl. moms i SEK/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_sek_spot_vat"
        else:
            self._attr_name = "Spotpris i SEK/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_sek_spot"
        self._attr_unique_id = f"{entry.entry_id}_{object_id_part}"
        self._attr_native_unit_of_measurement = "SEK/kWh"
        self._attr_suggested_display_precision = SEK_ROUNDING_DECIMALS
        self._attr_icon = ICON_CURRENCY_SEK

    def _update_sensor_specific_data(self) -> None:
        """Beräknar aktuellt spotpris i SEK/kWh samt statistikattribut för idag och imorgon."""
        if self._raw_current_spot_price_sek is not None:
            self._attr_native_value = round(
                self._raw_current_spot_price_sek * self._price_multiplier,
                SEK_ROUNDING_DECIMALS,
            )
        else:
            self._attr_native_value = None

        attrs: dict[str, Any] = {ATTR_PRICE_AREA: self._price_area}
        if (
            self.coordinator.last_update_success
            and self.coordinator.last_api_call_timestamp
        ):
            attrs[ATTR_LAST_API_UPDATE] = dt_util.as_local(
                self.coordinator.last_api_call_timestamp
            ).isoformat()

        if self.coordinator.data:
            today_date = dt_util.now().date()
            today_prices_raw = self.coordinator.data.get(today_date, [])
            raw_today_sek = self._format_raw_price_list_sek(today_prices_raw)
            attrs[ATTR_RAW_TODAY] = raw_today_sek
            if raw_today_sek:
                sek_values = [
                    float(p["SEK_per_kWh"]) for p in raw_today_sek if "SEK_per_kWh" in p
                ]
                if sek_values:
                    attrs[ATTR_MIN_PRICE_TODAY_SEK] = min(sek_values)
                    attrs[ATTR_MAX_PRICE_TODAY_SEK] = max(sek_values)

            tomorrow_prices_raw = self.coordinator.data.get(
                today_date + timedelta(days=1), []
            )
            raw_tomorrow_sek = self._format_raw_price_list_sek(tomorrow_prices_raw)
            attrs[ATTR_TOMORROW_PRICES_SEK] = raw_tomorrow_sek
            if raw_tomorrow_sek:
                tomorrow_sek_values = [
                    float(p["SEK_per_kWh"])
                    for p in raw_tomorrow_sek
                    if "SEK_per_kWh" in p
                ]
                if tomorrow_sek_values:
                    attrs[ATTR_MIN_PRICE_TOMORROW_SEK] = min(tomorrow_sek_values)
                    attrs[ATTR_MAX_PRICE_TOMORROW_SEK] = max(tomorrow_sek_values)

        self._attr_extra_state_attributes = attrs


class ElprisSpotVatSensorSEK(ElprisSpotSensorSEK):
    """Sensor som visar aktuellt spotpris inkl. 25 % moms i SEK/kWh."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
    ) -> None:
        """Initierar spotprissensorn inkl. moms i SEK/kWh.

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
        """
        super().__init__(coordinator, entry, price_area, include_vat=True)


class ElprisInklusivePaslagSensorSEK(BaseElprisSensor):
    """Sensor som visar totalpris (spotpris + påslag) i SEK/kWh."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
        *,
        include_vat: bool = False,
    ) -> None:
        """Initierar totalprissensorn i SEK/kWh (exkl. eller inkl. moms).

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            include_vat: Om True beräknas (spotpris + påslag) × 1,25 inkl. moms.
        """
        multiplier = VAT_MULTIPLIER if include_vat else 1.0
        super().__init__(coordinator, entry, price_area, price_multiplier=multiplier)
        if include_vat:
            self._attr_name = "Spotpris + påslag inkl. moms i SEK/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_sek_total_vat"
        else:
            self._attr_name = "Spotpris + påslag i SEK/kWh"
            object_id_part = f"elpris_kvart_{price_area.lower()}_sek_total"
        self._attr_unique_id = f"{entry.entry_id}_{object_id_part}"
        self._attr_native_unit_of_measurement = "SEK/kWh"
        self._attr_suggested_display_precision = SEK_ROUNDING_DECIMALS
        self._attr_icon = ICON_CURRENCY_SEK

    def _get_surcharge_sek_from_config(self) -> float:
        """Omvandlar konfigurerat påslag från öre/kWh till SEK/kWh (exkl. moms)."""
        return round(
            self._get_surcharge_ore_from_config() / 100.0, SEK_ROUNDING_DECIMALS
        )

    def _update_sensor_specific_data(self) -> None:
        """Beräknar aktuellt totalpris i SEK/kWh (med eventuell moms på hela beloppet) och attribut."""
        surcharge_sek_base = self._get_surcharge_sek_from_config()
        surcharge_sek_effective = round(
            surcharge_sek_base * self._price_multiplier, SEK_ROUNDING_DECIMALS
        )
        spot_sek_effective: float | None = None

        if self._raw_current_spot_price_sek is not None:
            spot_sek_base = round(
                self._raw_current_spot_price_sek, SEK_ROUNDING_DECIMALS
            )
            spot_sek_effective = round(
                self._raw_current_spot_price_sek * self._price_multiplier,
                SEK_ROUNDING_DECIMALS,
            )
            # Vid inkl. moms multipliceras hela beloppet (spotpris + påslag) med 1.25
            self._attr_native_value = round(
                (spot_sek_base + surcharge_sek_base) * self._price_multiplier,
                SEK_ROUNDING_DECIMALS,
            )
        else:
            self._attr_native_value = None

        attrs: dict[str, Any] = {
            ATTR_PRICE_AREA: self._price_area,
            ATTR_SPOT_PRICE_SEK_ON_SURCHARGE_SENSOR: spot_sek_effective,
            ATTR_SURCHARGE_APPLIED_SEK_ON_SURCHARGE_SENSOR: surcharge_sek_effective,
        }
        if (
            self.coordinator.last_update_success
            and self.coordinator.last_api_call_timestamp
        ):
            attrs[ATTR_LAST_API_UPDATE] = dt_util.as_local(
                self.coordinator.last_api_call_timestamp
            ).isoformat()

        if self.coordinator.data:
            today_prices_raw = self.coordinator.data.get(dt_util.now().date(), [])
            attrs[ATTR_RAW_TODAY] = self._format_raw_price_list_with_surcharge_sek(
                today_prices_raw, surcharge_sek_base
            )

        self._attr_extra_state_attributes = attrs


class ElprisInklusivePaslagVatSensorSEK(ElprisInklusivePaslagSensorSEK):
    """Sensor som visar totalpris (spotpris + påslag) inkl. 25 % moms i SEK/kWh."""

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
    ) -> None:
        """Initierar totalprissensorn inkl. moms i SEK/kWh.

        Args:
            coordinator: Datakoordinatorn för elområdet.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
        """
        super().__init__(coordinator, entry, price_area, include_vat=True)


class SurchargeDisplaySensorBase(SensorEntity):
    """Basklass för visningssensorer av det konfigurerade elpåslaget."""

    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = ICON_SURCHARGE_DISPLAY
    _attr_has_entity_name = True

    def __init__(
        self,
        entry: ConfigEntry[Any],
        price_area: str,
        sw_version: str = INTEGRATION_VERSION,
        *,
        price_multiplier: float = 1.0,
    ) -> None:
        """Initierar påslagssensorn och beräknar dess initiala värde.

        Args:
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            sw_version: Integrationens versionssträng.
            price_multiplier: Faktor för moms (1.0 exkl. moms, 1.25 inkl. 25 % moms).
        """
        self._entry = entry
        self._price_area = price_area
        self._price_multiplier = price_multiplier
        self._attr_device_info = _build_device_info(
            entry.entry_id, price_area, sw_version
        )
        self._update_surcharge_value()

    def _get_surcharge_ore_from_config(self) -> float:
        """Läser in konfigurerat elpåslag i öre/kWh från options eller grunddata.

        Returns:
            Påslaget i öre/kWh som flyttal.
        """
        surcharge_val = self._entry.options.get(
            CONF_SURCHARGE_ORE,
            self._entry.data.get(CONF_SURCHARGE_ORE, DEFAULT_SURCHARGE_ORE),
        )
        try:
            return float(surcharge_val)
        except (ValueError, TypeError):
            return DEFAULT_SURCHARGE_ORE

    def _update_surcharge_value(self) -> None:
        """Uppdaterar sensorns native_value utifrån det konfigurerade påslaget."""
        raise NotImplementedError


class SurchargeOreSensor(SurchargeDisplaySensorBase):
    """Sensor som visar det inställda elpåslaget exkl. moms i öre/kWh."""

    def __init__(
        self,
        entry: ConfigEntry[Any],
        price_area: str,
        sw_version: str = INTEGRATION_VERSION,
        *,
        include_vat: bool = False,
    ) -> None:
        """Initierar visningssensorn för påslag i öre/kWh (exkl. eller inkl. moms).

        Args:
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            sw_version: Integrationens versionssträng.
            include_vat: Om True visas påslaget inkl. 25 % moms.
        """
        if include_vat:
            self._attr_name = "Spotpris påslag inkl. moms Öre/kWh"
            self._attr_unique_id = (
                f"{entry.entry_id}_elpris_paslag_ore_vat_{price_area.lower()}"
            )
            multiplier = VAT_MULTIPLIER
        else:
            self._attr_name = "Spotpris påslag Öre/kWh"
            self._attr_unique_id = (
                f"{entry.entry_id}_elpris_paslag_ore_{price_area.lower()}"
            )
            multiplier = 1.0
        self._attr_native_unit_of_measurement = "öre/kWh"
        self._attr_suggested_display_precision = ORE_ROUNDING_DECIMALS
        super().__init__(entry, price_area, sw_version, price_multiplier=multiplier)

    def _update_surcharge_value(self) -> None:
        """Sätter sensorns native_value till påslaget avrundat i öre/kWh."""
        self._attr_native_value = round(
            self._get_surcharge_ore_from_config() * self._price_multiplier,
            ORE_ROUNDING_DECIMALS,
        )


class SurchargeVatOreSensor(SurchargeOreSensor):
    """Sensor som visar det inställda elpåslaget inkl. 25 % moms i öre/kWh."""

    def __init__(
        self,
        entry: ConfigEntry[Any],
        price_area: str,
        sw_version: str = INTEGRATION_VERSION,
    ) -> None:
        """Initierar visningssensorn för påslag inkl. moms i öre/kWh.

        Args:
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            sw_version: Integrationens versionssträng.
        """
        super().__init__(entry, price_area, sw_version, include_vat=True)


class SurchargeSEKSensor(SurchargeDisplaySensorBase):
    """Sensor som visar det inställda elpåslaget exkl. moms omräknat till SEK/kWh."""

    def __init__(
        self,
        entry: ConfigEntry[Any],
        price_area: str,
        sw_version: str = INTEGRATION_VERSION,
        *,
        include_vat: bool = False,
    ) -> None:
        """Initierar visningssensorn för påslag i SEK/kWh (exkl. eller inkl. moms).

        Args:
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            sw_version: Integrationens versionssträng.
            include_vat: Om True visas påslaget inkl. 25 % moms.
        """
        if include_vat:
            self._attr_name = "Spotpris påslag inkl. moms SEK/kWh"
            self._attr_unique_id = (
                f"{entry.entry_id}_elpris_paslag_sek_vat_{price_area.lower()}"
            )
            multiplier = VAT_MULTIPLIER
        else:
            self._attr_name = "Spotpris påslag SEK/kWh"
            self._attr_unique_id = (
                f"{entry.entry_id}_elpris_paslag_sek_{price_area.lower()}"
            )
            multiplier = 1.0
        self._attr_native_unit_of_measurement = "SEK/kWh"
        self._attr_suggested_display_precision = SEK_ROUNDING_DECIMALS
        super().__init__(entry, price_area, sw_version, price_multiplier=multiplier)

    def _update_surcharge_value(self) -> None:
        """Sätter sensorns native_value till påslaget omräknat till SEK/kWh."""
        surcharge_ore = self._get_surcharge_ore_from_config()
        self._attr_native_value = round(
            (surcharge_ore / 100.0) * self._price_multiplier,
            SEK_ROUNDING_DECIMALS,
        )


class SurchargeVatSEKSensor(SurchargeSEKSensor):
    """Sensor som visar det inställda elpåslaget inkl. 25 % moms i SEK/kWh."""

    def __init__(
        self,
        entry: ConfigEntry[Any],
        price_area: str,
        sw_version: str = INTEGRATION_VERSION,
    ) -> None:
        """Initierar visningssensorn för påslag inkl. moms i SEK/kWh.

        Args:
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
            sw_version: Integrationens versionssträng.
        """
        super().__init__(entry, price_area, sw_version, include_vat=True)


class ElprisDailyAverageSensorOre(
    CoordinatorEntity[ElprisDataUpdateCoordinator], SensorEntity
):
    """Sensor som visar dagens snittspotpris exkl. moms i öre/kWh direkt när priserna hämtats."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "öre/kWh"
    _attr_suggested_display_precision = ORE_ROUNDING_DECIMALS
    _attr_icon = ICON_DAILY_AVERAGE

    def __init__(
        self,
        coordinator: ElprisDataUpdateCoordinator,
        entry: ConfigEntry[Any],
        price_area: str,
    ) -> None:
        """Initierar sensorn för dagens snittpris och sätter värdet direkt från nedladdad data.

        Args:
            coordinator: Datakoordinatorn med de uträknade dygnsmedelpriserna.
            entry: Aktuell konfigurationspost.
            price_area: Valt svenskt elområde.
        """
        super().__init__(coordinator)
        self._entry = entry
        self._price_area = price_area
        self._unsub_midnight_timer: CALLBACK_TYPE | None = None
        self._attr_name = "Dagens snittpris i öre/kWh"
        self._attr_unique_id = (
            f"{entry.entry_id}_elpris_kvart_{price_area.lower()}_ore_daily_average"
        )
        self._attr_device_info = _build_device_info(
            entry.entry_id, price_area, coordinator.sw_version
        )
        # Sätt värde och attribut direkt vid skapande utifrån de nedladdade priserna
        self._update_daily_average_data()

    async def async_added_to_hass(self) -> None:
        """Skriver initialt snittpris till Home Assistant och schemalägger dygnsskiftestimer."""
        await super().async_added_to_hass()
        self._update_daily_average_data()
        self.async_write_ha_state()
        self._schedule_next_midnight_update()

    async def async_will_remove_from_hass(self) -> None:
        """Avregistrerar dygnsskiftestimern när entiteten tas bort."""
        if self._unsub_midnight_timer is not None:
            self._unsub_midnight_timer()
            self._unsub_midnight_timer = None
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Uppdaterar dagens snittpris omedelbart när koordinatorn har laddat ner ny prisdata."""
        if self.coordinator.last_update_success:
            self._update_daily_average_data()
        else:
            self._attr_native_value = None
        super()._handle_coordinator_update()

    @callback
    def _update_daily_average_data(self) -> None:
        """Läser ut dagens uträknade snittpris i öre/kWh samt kompletterande statistikattribut."""
        today_date = dt_util.now().date()
        tomorrow_date = today_date + timedelta(days=1)

        today_prices = (
            self.coordinator.data.get(today_date, []) if self.coordinator.data else []
        )

        # Hämta förberäknat dygnssnitt från koordinatorn med fallback till direkt uträkning
        avg_today = self.coordinator.daily_average_ore.get(today_date)
        if avg_today is None and today_prices:
            avg_today = self.coordinator.calculate_average_ore(today_prices)

        self._attr_native_value = avg_today

        attrs: dict[str, Any] = {ATTR_PRICE_AREA: self._price_area}
        if (
            self.coordinator.last_update_success
            and self.coordinator.last_api_call_timestamp
        ):
            attrs[ATTR_LAST_API_UPDATE] = dt_util.as_local(
                self.coordinator.last_api_call_timestamp
            ).isoformat()

        if today_prices:
            ore_values: list[float] = []
            for item in today_prices:
                try:
                    ore_values.append(
                        round(
                            float(item["SEK_per_kWh"]) * 100.0,
                            ORE_ROUNDING_DECIMALS,
                        )
                    )
                except (KeyError, TypeError, ValueError):
                    continue
            attrs[ATTR_PRICE_POINTS_TODAY] = len(ore_values)
            if ore_values:
                attrs[ATTR_MIN_PRICE_TODAY_ORE] = min(ore_values)
                attrs[ATTR_MAX_PRICE_TODAY_ORE] = max(ore_values)

        avg_tomorrow = self.coordinator.daily_average_ore.get(tomorrow_date)
        if avg_tomorrow is None and self.coordinator.data:
            tomorrow_prices = self.coordinator.data.get(tomorrow_date, [])
            if tomorrow_prices:
                avg_tomorrow = self.coordinator.calculate_average_ore(tomorrow_prices)
        if avg_tomorrow is not None:
            attrs[ATTR_TOMORROW_AVERAGE_ORE] = avg_tomorrow

        self._attr_extra_state_attributes = attrs

    @callback
    def _schedule_next_midnight_update(self) -> None:
        """Schemalägger uppdatering vid nästkommande midnatt (00:00:00 lokal tid)."""
        if self._unsub_midnight_timer is not None:
            self._unsub_midnight_timer()
            self._unsub_midnight_timer = None

        now = dt_util.now()
        next_midnight = (now + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        self._unsub_midnight_timer = async_track_point_in_time(
            self.hass, self._async_midnight_update_callback, next_midnight
        )

    @callback
    def _async_midnight_update_callback(self, now_triggered: DateTime) -> None:
        """Byter automatiskt till det nya dygnets snittpris vid midnatt om priserna redan hämtats.

        Args:
            now_triggered: Tidpunkten då midnattstimern utlöstes.
        """
        self._update_daily_average_data()
        if self.hass:
            self.async_write_ha_state()
        self._schedule_next_midnight_update()
