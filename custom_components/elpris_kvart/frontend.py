# Version: 2026-12-06 - Asynkron statisk registrering av Lovelace-kortet elpris-kvart-card.js
"""Hanterar registrering av integrationens inbyggda Lovelace Custom Card i Home Assistant."""

import logging
from pathlib import Path

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .const import CARD_FILENAME, CARD_URL_PATH, DOMAIN

_LOGGER = logging.getLogger(__name__)

# Typad HassKey så att statisk sökväg och JS-modul endast registreras en gång per HA-instans
DATA_CARD_REGISTERED: HassKey[bool] = HassKey(f"{DOMAIN}_card_registered")


def get_card_file_path() -> Path:
    """Returnerar den absoluta filsökvägen till det inbyggda dashboard-kortet.

    Returns:
        Path-objekt som pekar på custom_components/elpris_kvart/frontend/elpris-kvart-card.js.
    """
    return Path(__file__).parent / "frontend" / CARD_FILENAME


async def async_register_frontend(hass: HomeAssistant, sw_version: str) -> bool:
    """Registrerar kortets statiska JS-resurs och laddar in den automatiskt i Lovelace.

    Funktionen är idempotent och säker att anropa även i lättviktiga testmiljöer där
    Home Assistants HTTP- eller Frontend-komponent inte har startats.

    Args:
        hass: Home Assistant-instansen.
        sw_version: Integrationens versionssträng som används för cache-busting (?v=...).

    Returns:
        True om kortet registrerades (eller redan var registrerat), annars False.
    """
    if hass.data.get(DATA_CARD_REGISTERED):
        return True

    card_path = get_card_file_path()
    # Kör filsystemskontroll via executor så att händelseloopen aldrig blockeras
    file_exists = await hass.async_add_executor_job(card_path.is_file)
    if not file_exists:
        _LOGGER.warning(
            "Kortfilen %s saknas på disk; hoppar över frontend-registrering.",
            card_path,
        )
        return False

    http_component = getattr(hass, "http", None)
    if http_component is None:
        _LOGGER.debug(
            "HTTP-komponenten är inte aktiv i denna instans; hoppar över statisk registrering."
        )
        return False

    await http_component.async_register_static_paths(
        [
            StaticPathConfig(
                url_path=CARD_URL_PATH,
                path=str(card_path),
                cache_headers=False,
            )
        ]
    )

    versioned_url = f"{CARD_URL_PATH}?v={sw_version}"
    if DATA_EXTRA_MODULE_URL in hass.data:
        add_extra_js_url(hass, versioned_url)

    hass.data[DATA_CARD_REGISTERED] = True
    _LOGGER.info(
        "Registrerade inbyggt Lovelace-kort för Elpris Kvart på %s.",
        versioned_url,
    )
    return True
