# Elpris Kvart (Home Assistant Integration)

![Version](https://img.shields.io/badge/version-1.4.0-blue.svg)
![Home Assistant](https://img.shields.io/badge/home%20assistant-component-orange.svg)

**Elpris Kvart** är en anpassad integration (Custom Component) för Home Assistant som hämtar svenska elpriser (spotpriser) och presenterar dem med 15-minuters upplösning (kvartspriser). Integrationen hanterar automatiskt enhetsomvandling mellan SEK/kWh och öre/kWh, lägger på ditt konfigurerade elpåslag och presenterar både spotpris, påslag och totalpris i dedikerade sensorer.

Integrationen är utvecklad och validerad för moderna Home Assistant-versioner (2026.11+) där prissättning på elmarknaden sker per kvart (00, 15, 30, 45).

## Funktioner

* **Kvartspriser (15 min):** Uppdaterar aktuellt elpris exakt vid varje kvartsskifte (`xx:00`, `xx:15`, `xx:30`, `xx:45`) för att spegla Nord Pools kvartshandel.
* **Data från öppen API-källa:** Hämtar prisdata asynkront från [Elpriset just nu](https://www.elprisetjustnu.se).
* **Konfigurerbart påslag i UI:** Lägg till ditt eget påslag i öre/kWh (t.ex. elhandelsavgift, elcertifikat eller skatter) via konfigurations- eller alternativflödet.
* **Dubbla enheter:** Visar priser parallellt i både **öre/kWh** och **SEK/kWh**.
* **Sex tydliga sensorer per elområde:**
  * Spotpris i öre/kWh och SEK/kWh.
  * Totalpris (spotpris + påslag) i öre/kWh och SEK/kWh.
  * Konfigurerat påslag i öre/kWh och SEK/kWh.
* **Automatisk hämtning av morgondagens priser:** Hämtar automatiskt nästa dygns priser efter kl. 14:00 lokal tid och försöker igen var 30:e minut om publiceringen är försenad.
* **Inga externa paketberoenden:** Använder Home Assistants inbyggda asynkrona HTTP-session (`aiohttp`).

---

## Installation

### Alternativ 1: HACS (Rekommenderas)
1. Öppna **HACS** i Home Assistant.
2. Gå till **Integrationer** och öppna menyn uppe till höger (**Anpassade arkiv** / *Custom repositories*).
3. Lägg till URL:en `https://github.com/AlleHj/elpris-kvart` och välj kategori **Integration**.
4. Klicka på **Ladda ner** på **Elpris Kvart**.
5. Starta om Home Assistant.

### Alternativ 2: Manuell installation
1. Ladda ner källkoden från detta arkiv.
2. Kopiera mappen `custom_components/elpris_kvart` till din Home Assistant-mapp `config/custom_components/elpris_kvart`.
3. Starta om Home Assistant.

---

## Konfiguration

All konfiguration sker i Home Assistants användargränssnitt:

1. Gå till **Inställningar** -> **Enheter & Tjänster**.
2. Klicka på **Lägg till integrering** nere till höger.
3. Sök efter **Elpris Kvart**.
4. Fyll i:
   * **Elområde:** `SE1`, `SE2`, `SE3` eller `SE4`.
   * **Elpåslag (öre/kWh):** Ditt påslag i öre per kWh (t.ex. `15.50`).

### Ändra påslag i efterhand
1. Gå till **Inställningar** -> **Enheter & Tjänster** -> **Elpris Kvart**.
2. Klicka på **Konfigurera**.
3. Ange nytt påslag i öre/kWh och spara – integrationen laddas om automatiskt med det nya värdet.

---

## Sensorer och Attribut

Integrationen skapar en tjänsteenhet (`Elpris Kvart (SE1–SE4)`) med sex sensorer:

| Sensor (Namn) | Beskrivning | Enhet | Uppdateras |
| :--- | :--- | :--- | :--- |
| **Spotpris i öre/kWh** | Aktuellt spotpris exklusive påslag. | `öre/kWh` | Varje kvart |
| **Spotpris + påslag i öre/kWh** | Spotpris plus konfigurerat påslag. | `öre/kWh` | Varje kvart |
| **Spotpris i SEK/kWh** | Aktuellt spotpris i kronor per kWh. | `SEK/kWh` | Varje kvart |
| **Spotpris + påslag i SEK/kWh** | Spotpris plus påslag i kronor per kWh. | `SEK/kWh` | Varje kvart |
| **Spotpris påslag Öre/kWh** | Visar nuvarande inställt påslag. | `öre/kWh` | Vid ändring |
| **Spotpris påslag SEK/kWh** | Visar nuvarande påslag omräknat till kronor. | `SEK/kWh` | Vid ändring |

### Extra attribut
* **Gemensamma attribut:** `price_area`, `last_api_data_update`, `raw_today`.
* **Spotprissensor i öre/kWh:** `min_price_today_ore`, `max_price_today_ore`, `tomorrow_hourly_prices_ore`, `min_price_tomorrow_ore`, `max_price_tomorrow_ore`.
* **Spotprissensor i SEK/kWh:** `min_price_today_sek`, `max_price_today_sek`, `tomorrow_hourly_prices_sek`, `min_price_tomorrow_sek`, `max_price_tomorrow_sek`.
* **Totalprissensorer (med påslag):** `spot_price_ore` / `spot_price_sek` samt `surcharge_applied_ore` / `surcharge_applied_sek`.

---

## Exempel på Automation (YAML)

Starta exempelvis varmvattenberedare eller elbilsladdning när totalpriset i SE3 understiger 50 öre/kWh:

```yaml
automation:
  - alias: "Starta last vid lågt kvartspris"
    trigger:
      - platform: numeric_state
        entity_id: sensor.elpris_kvart_se3_spotpris_paslag_i_ore_kwh
        below: 50
    action:
      - action: switch.turn_on
        target:
          entity_id: switch.elbilsladdare
```

---

## Teknisk Beskrivning

### Datahämtning och koordinator
Integrationen använder `ElprisDataUpdateCoordinator` (lagrad typat i `entry.runtime_data`) mot `https://www.elprisetjustnu.se/api/v1/prices/{ÅÅÅÅ}/{MM-DD}_{ELOMRÅDE}.json`:
* Koordinatorn kontrollerar status en gång i timmen och hämtar dagens prislista om den saknas i minnet.
* Efter kl. 14:00 lokal tid hämtas morgondagens prislista. Om priserna ännu inte publicerats växlar koordinatorn till 30 minuters återförsöksintervall tills hämtningen lyckas.
* Prisdata äldre än två dygn rensas automatiskt för att hålla minnesanvändningen minimal.

### Kvartsvis uppdatering utan pollning
Sensorerna har `_attr_should_poll = False` och schemalägger med `async_track_point_in_time` en exakt callback vid nästa kvartsskifte (`00`, `15`, `30`, `45`). Vid kvartsskiftet slås den aktuella kvartens pris upp direkt ur koordinatorns cachade prislista utan nätverksanrop.

### Felsökning och debug-loggning
För utökad felsökning i `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.elpris_kvart: debug
```
