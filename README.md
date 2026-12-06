# Elpris Kvart (Home Assistant Integration)

![Version](https://img.shields.io/badge/version-1.5.1-blue.svg)
![Home Assistant](https://img.shields.io/badge/home%20assistant-component-orange.svg)

**Elpris Kvart** är en anpassad integration (Custom Component) för Home Assistant som hämtar svenska elpriser (spotpriser) och presenterar dem med 15-minuters upplösning (kvartspriser). Integrationen hanterar automatiskt enhetsomvandling mellan SEK/kWh och öre/kWh, lägger på ditt konfigurerade elpåslag och visar priser både **exklusive** och **inklusive 25 % moms** samt **dagens snittpris** i dedikerade sensorer.

Integrationen är utvecklad och validerad för moderna Home Assistant-versioner (2026.11+) där prissättning på elmarknaden sker per kvart (`00`, `15`, `30`, `45`).

## Funktioner

* **Kvartspriser (15 min):** Uppdaterar aktuellt elpris exakt vid varje kvartsskifte (`xx:00`, `xx:15`, `xx:30`, `xx:45`) för att spegla Nord Pools kvartshandel.
* **Både exkl. och inkl. 25 % moms:** Varje prissensor finns både exklusive moms och i en motsvarande entitet inklusive 25 % moms (`× 1,25` på hela beloppet), utan extra inställningsval.
* **Dagens snittpris:** Beräknar och sätter dagens snittspotpris i `öre/kWh` direkt när priserna laddas ner från API:et.
* **Data från öppen API-källa:** Hämtar prisdata asynkront från [Elpriset just nu](https://www.elprisetjustnu.se).
* **Konfigurerbart påslag i UI:** Lägg till ditt eget påslag i öre/kWh (t.ex. elhandelsavgift eller elcertifikat) via konfigurations- eller alternativflödet.
* **Dubbla enheter:** Visar priser parallellt i både **öre/kWh** och **SEK/kWh**.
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
   * **Elpåslag (öre/kWh):** Ditt påslag i öre per kWh exkl. moms (t.ex. `15.50`).

### Ändra påslag i efterhand
1. Gå till **Inställningar** -> **Enheter & Tjänster** -> **Elpris Kvart**.
2. Klicka på **Konfigurera**.
3. Ange nytt påslag i öre/kWh och spara – integrationen laddas om automatiskt med det nya värdet.

---

## Sensorer och Attribut

Integrationen skapar en tjänsteenhet (`Elpris Kvart (SE1–SE4)`) med totalt **13 sensorer**:

### Sensorer exklusive moms
| Sensor (Namn) | Beskrivning | Enhet | Uppdateras |
| :--- | :--- | :--- | :--- |
| **Spotpris i öre/kWh** | Aktuellt spotpris exklusive moms och påslag. | `öre/kWh` | Varje kvart |
| **Spotpris + påslag i öre/kWh** | Spotpris plus konfigurerat påslag exklusive moms. | `öre/kWh` | Varje kvart |
| **Spotpris i SEK/kWh** | Aktuellt spotpris i kronor per kWh exklusive moms. | `SEK/kWh` | Varje kvart |
| **Spotpris + påslag i SEK/kWh** | Spotpris plus påslag i kronor per kWh exklusive moms. | `SEK/kWh` | Varje kvart |
| **Spotpris påslag Öre/kWh** | Visar nuvarande inställt påslag exklusive moms. | `öre/kWh` | Vid ändring |
| **Spotpris påslag SEK/kWh** | Visar nuvarande påslag omräknat till kronor exklusive moms. | `SEK/kWh` | Vid ändring |

### Sensorer inklusive 25 % moms
| Sensor (Namn) | Beskrivning | Enhet | Uppdateras |
| :--- | :--- | :--- | :--- |
| **Spotpris inkl. moms i öre/kWh** | Aktuellt spotpris inklusive 25 % moms (`spot × 1,25`). | `öre/kWh` | Varje kvart |
| **Spotpris + påslag inkl. moms i öre/kWh** | Hela beloppet inklusive 25 % moms (`(spot + påslag) × 1,25`). | `öre/kWh` | Varje kvart |
| **Spotpris inkl. moms i SEK/kWh** | Aktuellt spotpris i kronor inklusive 25 % moms. | `SEK/kWh` | Varje kvart |
| **Spotpris + påslag inkl. moms i SEK/kWh** | Hela beloppet i kronor inklusive 25 % moms (`(spot + påslag) × 1,25`). | `SEK/kWh` | Varje kvart |
| **Spotpris påslag inkl. moms Öre/kWh** | Visar inställt påslag inklusive 25 % moms. | `öre/kWh` | Vid ändring |
| **Spotpris påslag inkl. moms SEK/kWh** | Visar inställt påslag i kronor inklusive 25 % moms. | `SEK/kWh` | Vid ändring |

### Snittprissensor
| Sensor (Namn) | Beskrivning | Enhet | Uppdateras |
| :--- | :--- | :--- | :--- |
| **Dagens snittpris i öre/kWh** | Dygnets genomsnittliga spotpris exkl. moms i öre/kWh. | `öre/kWh` | Direkt vid nedladdning & midnatt |

### Extra attribut
* **Gemensamma attribut:** `price_area`, `last_api_data_update`, `raw_today` (på `inkl. moms`-entiteterna anges alla värden i listorna och min/max inklusive 25 % moms).
* **Spotprissensorer i öre/kWh (exkl. & inkl. moms):** `min_price_today_ore`, `max_price_today_ore`, `tomorrow_hourly_prices_ore`, `min_price_tomorrow_ore`, `max_price_tomorrow_ore`.
* **Spotprissensorer i SEK/kWh (exkl. & inkl. moms):** `min_price_today_sek`, `max_price_today_sek`, `tomorrow_hourly_prices_sek`, `min_price_tomorrow_sek`, `max_price_tomorrow_sek`.
* **Totalprissensorer (med påslag, exkl. & inkl. moms):** `spot_price_ore` / `spot_price_sek` samt `surcharge_applied_ore` / `surcharge_applied_sek`.
* **Dagens snittpris i öre/kWh:** `price_points_today`, `min_price_today_ore`, `max_price_today_ore` samt `tomorrow_average_price_ore` (när morgondagens priser har laddats ner).

---

## Exempel på Automation (YAML)

Starta exempelvis varmvattenberedare eller elbilsladdning när nuvarande spotpris understiger dagens snittpris i SE3:

```yaml
automation:
  - alias: "Starta last när priset ligger under dagens snittpris"
    trigger:
      - platform: numeric_state
        entity_id: sensor.elpris_kvart_se3_spotpris_i_ore_kwh
        below: sensor.elpris_kvart_se3_dagens_snittpris_i_ore_kwh
    action:
      - action: switch.turn_on
        target:
          entity_id: switch.elbilsladdare
```

---

## Teknisk Beskrivning

### Datahämtning, snittberäkning och koordinator
Integrationen använder `ElprisDataUpdateCoordinator` (lagrad typat i `entry.runtime_data`) mot `https://www.elprisetjustnu.se/api/v1/prices/{ÅÅÅÅ}/{MM-DD}_{ELOMRÅDE}.json`:
* Koordinatorn kontrollerar status en gång i timmen, hämtar dagens prislista om den saknas i minnet och beräknar **omedelbart** dygnsmedelpriset i öre/kWh.
* Efter kl. 14:00 lokal tid hämtas morgondagens prislista (och morgondagens snittpris beräknas direkt). Om priserna ännu inte publicerats växlar koordinatorn till 30 minuters återförsöksintervall tills hämtningen lyckas.
* Prisdata och snittpriser äldre än två dygn rensas automatiskt för att hålla minnesanvändningen minimal.

### Kvartsvis uppdatering utan pollning
Kvartsprissensorerna har `_attr_should_poll = False` och schemalägger med `async_track_point_in_time` en exakt callback vid nästa kvartsskifte (`00`, `15`, `30`, `45`). Vid kvartsskiftet slås den aktuella kvartens pris upp direkt ur koordinatorns cachade prislista utan nätverksanrop. Sensorn för dagens snittpris sätts direkt när priserna laddats ner och skiftar automatiskt vid midnatt (`00:00:00`) om morgondagens priser redan är cachade.

### Felsökning och debug-loggning
För utökad felsökning i `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.elpris_kvart: debug
```
