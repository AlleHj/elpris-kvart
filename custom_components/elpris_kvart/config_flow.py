# Version: 2026-12-06 - Borttagen utfasad CONNECTION_CLASS, moderniserad OptionsFlow, probatio-schema, strikt typning och svenska kommentarer
"""Konfigurations- och alternativflöde (ConfigFlow & OptionsFlow) för Elpris Kvart."""

import logging
from typing import Any

import probatio as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_PRICE_AREA,
    CONF_SURCHARGE_ORE,
    DEFAULT_PRICE_AREA,
    DEFAULT_SURCHARGE_ORE,
    DOMAIN,
    INTEGRATION_NAME,
    PRICE_AREAS,
)

_LOGGER = logging.getLogger(__name__)


class ElprisKvartOptionsFlowHandler(OptionsFlow):
    """Hanterar ändring av alternativ (elpåslag) för en befintlig konfigurationspost."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Visar och sparar ändringar i alternativformuläret.

        Args:
            user_input: Nya alternativvärden från användaren eller None vid öppning.

        Returns:
            Ett ConfigFlowResult som visar formuläret eller sparar de uppdaterade alternativen.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                surcharge = float(user_input[CONF_SURCHARGE_ORE])
                if surcharge < 0:
                    errors["base"] = "negative_surcharge"
                else:
                    updated_options = {
                        **self.config_entry.options,
                        CONF_SURCHARGE_ORE: surcharge,
                    }
                    return self.async_create_entry(title="", data=updated_options)
            except (KeyError, TypeError, ValueError):
                errors["base"] = "invalid_surcharge_format"

        # Hämta nuvarande påslag från options med fallback till ursprunglig data
        current_surcharge = float(
            self.config_entry.options.get(
                CONF_SURCHARGE_ORE,
                self.config_entry.data.get(CONF_SURCHARGE_ORE, DEFAULT_SURCHARGE_ORE),
            )
        )

        options_schema = vol.Schema(
            {
                vol.Required(
                    CONF_SURCHARGE_ORE, default=current_surcharge
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.0,
                        step=0.01,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="öre",
                    )
                ),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=options_schema,
            errors=errors,
            description_placeholders={
                "surcharge_help_text": "Ändra ditt elpåslag i öre per kWh."
            },
        )


class ElprisKvartConfigFlow(ConfigFlow, domain=DOMAIN):
    """Hanterar konfigurationsflödet vid installation av Elpris Kvart."""

    VERSION = 1

    async def _validate_input(self, user_input: dict[str, Any]) -> bool:
        """Validerar användarens inmatade elområde och påslag.

        Args:
            user_input: Uppslagsverk med valda konfigurationsvärden från formuläret.

        Returns:
            True om både elområde och påslag är giltiga, annars False.
        """
        if user_input.get(CONF_PRICE_AREA) not in PRICE_AREAS:
            _LOGGER.warning(
                "Ogiltigt elområde angavs: %s", user_input.get(CONF_PRICE_AREA)
            )
            return False
        try:
            surcharge = float(user_input[CONF_SURCHARGE_ORE])
            if surcharge < 0:
                _LOGGER.warning("Ogiltigt negativt påslag angavs: %s", surcharge)
                return False
        except (KeyError, TypeError, ValueError):
            _LOGGER.warning(
                "Ogiltigt format för påslag: %s", user_input.get(CONF_SURCHARGE_ORE)
            )
            return False
        return True

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Hanterar det inledande konfigurationssteget i användargränssnittet.

        Args:
            user_input: Inmatade värden från användaren eller None vid första visning.

        Returns:
            Ett ConfigFlowResult som antingen visar formuläret eller skapar posten.
        """
        errors: dict[str, str] = {}

        if user_input is not None:
            price_area = str(user_input[CONF_PRICE_AREA])

            # Unikt ID baseras på valt elområde så att dubbla identiska poster förhindras
            await self.async_set_unique_id(f"elpris_kvart_config_{price_area.lower()}")
            self._abort_if_unique_id_configured()

            if await self._validate_input(user_input):
                return self.async_create_entry(
                    title=f"{INTEGRATION_NAME} ({price_area})",
                    data=user_input,
                )
            errors["base"] = "invalid_input"

        data_schema = vol.Schema(
            {
                vol.Required(CONF_PRICE_AREA, default=DEFAULT_PRICE_AREA): vol.In(
                    PRICE_AREAS
                ),
                vol.Required(
                    CONF_SURCHARGE_ORE, default=DEFAULT_SURCHARGE_ORE
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0.0,
                        step=0.01,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="öre",
                    )
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={
                "surcharge_help_text": (
                    "Ange ditt elpåslag i öre per kWh "
                    "(t.ex. 1.25 för 1,25 öre). Detta påslag kommer att "
                    "adderas till spotpriset."
                )
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> ElprisKvartOptionsFlowHandler:
        """Returnerar hanteraren för alternativflödet (OptionsFlow).

        Args:
            config_entry: Aktuell konfigurationspost (hanteras automatiskt av basklassen).

        Returns:
            En ny instans av ElprisKvartOptionsFlowHandler.
        """
        return ElprisKvartOptionsFlowHandler()
