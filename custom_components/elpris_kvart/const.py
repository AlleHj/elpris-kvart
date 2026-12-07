# Version: 2026-12-07 - Synkad fallback-version 1.7.0 mot manifest.json för auto-bump-säker CI
"""Konstanter för Home Assistant-integrationen Elpris Kvart."""

from homeassistant.const import Platform

DOMAIN = "elpris_kvart"
PLATFORMS: list[Platform] = [Platform.SENSOR]

# Integrationsidentitet och fallback-version (primär version läses från manifest.json vid setup)
INTEGRATION_NAME = "Elpris Kvart"
INTEGRATION_VERSION: str = "1.7.0"
MANUFACTURER = "Custom Elpris"
MODEL = "Price API (SE)"

# Svensk mervärdesskatt (25 % moms -> faktor 1.25)
VAT_MULTIPLIER: float = 1.25

# Frontend-resurs och historikinställningar för inbyggt Lovelace-kort
CARD_FILENAME = "elpris-kvart-card.js"
CARD_URL_PATH = f"/{DOMAIN}/{CARD_FILENAME}"
MAX_HISTORY_CACHE_DAYS = 90
MAX_SUMMARY_DAYS = 31
MAX_RANGE_DAYS = 31
DEFAULT_SUMMARY_DAYS = 7

# WebSocket-kommandon för dashboard-kortet
WS_TYPE_CONFIG_INFO = f"{DOMAIN}/config_info"
WS_TYPE_GET_DAY_PRICES = f"{DOMAIN}/get_day_prices"
WS_TYPE_GET_PERIOD_SUMMARY = f"{DOMAIN}/get_period_summary"
WS_TYPE_GET_RANGE_PRICES = f"{DOMAIN}/get_range_prices"

# Standardvärden för konfiguration
DEFAULT_PRICE_AREA = "SE4"
DEFAULT_SURCHARGE_ORE = 0.0
PRICE_AREAS = ["SE1", "SE2", "SE3", "SE4"]

# API-inställningar
API_BASE_URL = "https://www.elprisetjustnu.se/api/v1/prices"
API_TIMEOUT_SECONDS = 20

# Konfigurationsnycklar
CONF_PRICE_AREA = "price_area"
CONF_SURCHARGE_ORE = "surcharge_ore"  # Påslag anges alltid i öre/kWh i UI

# Tidsintervall för datahämtning
DAILY_FETCH_HOUR = 14
RETRY_INTERVAL_MINUTES = 30
NORMAL_UPDATE_INTERVAL_HOURS = 1

# Gemensamma sensorattribut
ATTR_PRICE_AREA = "price_area"
ATTR_LAST_API_UPDATE = "last_api_data_update"
ATTR_RAW_TODAY = "raw_today"

# Attribut för dagens snittprissensor
ATTR_PRICE_POINTS_TODAY = "price_points_today"
ATTR_TOMORROW_AVERAGE_ORE = "tomorrow_average_price_ore"

# Attribut för sensorer i öre/kWh
ATTR_TOMORROW_PRICES_ORE = "tomorrow_hourly_prices_ore"
ATTR_MIN_PRICE_TODAY_ORE = "min_price_today_ore"
ATTR_MAX_PRICE_TODAY_ORE = "max_price_today_ore"
ATTR_MIN_PRICE_TOMORROW_ORE = "min_price_tomorrow_ore"
ATTR_MAX_PRICE_TOMORROW_ORE = "max_price_tomorrow_ore"
ATTR_SPOT_PRICE_ORE_ON_SURCHARGE_SENSOR = "spot_price_ore"
ATTR_SURCHARGE_APPLIED_ORE_ON_SURCHARGE_SENSOR = "surcharge_applied_ore"

# Attribut för sensorer i SEK/kWh
ATTR_TOMORROW_PRICES_SEK = "tomorrow_hourly_prices_sek"
ATTR_MIN_PRICE_TODAY_SEK = "min_price_today_sek"
ATTR_MAX_PRICE_TODAY_SEK = "max_price_today_sek"
ATTR_MIN_PRICE_TOMORROW_SEK = "min_price_tomorrow_sek"
ATTR_MAX_PRICE_TOMORROW_SEK = "max_price_tomorrow_sek"
ATTR_SPOT_PRICE_SEK_ON_SURCHARGE_SENSOR = "spot_price_sek"
ATTR_SURCHARGE_APPLIED_SEK_ON_SURCHARGE_SENSOR = "surcharge_applied_sek"

# Ikoner
ICON_CURRENCY_SEK = "mdi:currency-sek"
ICON_SURCHARGE_DISPLAY = "mdi:cash-plus"
ICON_DAILY_AVERAGE = "mdi:chart-line"
