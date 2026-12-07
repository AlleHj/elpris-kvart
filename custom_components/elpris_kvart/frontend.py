# Version: 2026-12-07 - Asynkron statisk registrering av elpris-kvart-card.js med innehållshash för automatisk cache-busting
"""Hanterar registrering av integrationens inbyggda Lovelace Custom Card i Home Assistant."""

import hashlib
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


def _compute_card_content_hash(card_path: Path) -> str | None:
    """Kontrollerar att kortfilen finns på disk och beräknar en kort SHA-256-hash av innehållet.

    Körs alltid i en bakgrundstråd via hass.async_add_executor_job så att händelseloopen
    hålls fri från blockerande fil-I/O.

    Args:
        card_path: Sökväg till JavaScript-filen på disk.

    Returns:
        De första 8 tecknen av filens SHA-256-hash, eller None om filen saknas.
    """
    if not card_path.is_file():
        return None
    digest = hashlib.sha256(card_path.read_bytes()).hexdigest()
    return digest[:8]


async def async_register_frontend(hass: HomeAssistant, sw_version: str) -> bool:
    """Registrerar kortets statiska JS-resurs och laddar in den automatiskt i Lovelace.

    Funktionen är idempotent och inkluderar en innehållshash i query-strängen (?v=...)
    så att webbläsaren automatiskt hämtar den senaste versionen när kortfilen har uppdaterats.

    Args:
        hass: Home Assistant-instansen.
        sw_version: Integrationens versionssträng.

    Returns:
        True om kortet registrerades (eller redan var registrerat), annars False.
    """
    if hass.data.get(DATA_CARD_REGISTERED):
        return True

    card_path = get_card_file_path()
    # Kör filkontroll och hashberäkning via executor så att händelseloopen aldrig blockeras
    content_hash = await hass.async_add_executor_job(
        _compute_card_content_hash, card_path
    )
    if content_hash is None:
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

    versioned_url = f"{CARD_URL_PATH}?v={sw_version}-{content_hash}"
    if DATA_EXTRA_MODULE_URL in hass.data:
        add_extra_js_url(hass, versioned_url)

    hass.data[DATA_CARD_REGISTERED] = True
    _LOGGER.info(
        "Registrerade inbyggt Lovelace-kort för Elpris Kvart på %s.",
        versioned_url,
    )
    return True
