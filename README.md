# Elpris Kvart (Home Assistant Integration & Dashboard-kort)

![Version](https://img.shields.io/badge/version-1.7.0-blue.svg)
![Home Assistant](https://img.shields.io/badge/home%20assistant-component-orange.svg)

**Elpris Kvart** är en anpassad integration (Custom Component) för Home Assistant som hämtar svenska elpriser (spotpriser) med 15-minuters upplösning (kvartspriser), skapar **13 färdiga sensorer** (både exkl. och inkl. 25 % moms samt dagens snittpris) och levererar ett **inbyggt, interaktivt Lovelace Dashboard-kort (`custom:elpris-kvart-card`)** med visuell kortredigerare – helt utan extra tillägg eller manuell resursregistrering.

Integrationen är utvecklad och validerad för moderna Home Assistant-versioner (2026.11+) där prissättning på elmarknaden sker per kvart (`00`, `15`, `30`, `45`).

---

## Funktioner

* **Inbyggt Dashboard-kort (`Elpris Kvart – Prisgraf & Analys`):**
  * **96-kvartsgraf för hela dygnet (`00:00`–`23:45`)** med dynamisk färgkodning (lågt/medel/högt), streckad medelprislinje och live `"Nu"`-markör med nästa kvarts prisförändring.
  * **Gårdagens elpriser i grått:** Rita in föregående dygns priskurva i samma graf för direkt jämförelse kvart för kvart.
  * **Historik bakåt i tiden:** Bläddra fritt bland tidigare datum med `◀` / datumväljare / `▶` – hämtas asynkront via integrationens WebSocket-API med lokal LRU-cache utan att belasta Home Assistants Recorder-databas.
  * **Flera vyer (`Idag`, `Imorgon`, `48h`, `7 dagar` och `Period`):** Se morgondagens kvartar efter kl. 14:00, en sammanslagen 48-timmarsvy över midnatt, en klickbar 7-dagarsöversikt eller en **valfri tidsperiod (`Från`–`Till` upp till 31 dygn, med snabbval `3d`, `7d`, `14d`, `30d`)** i full kvartsupplösning.
  * **Interaktiv Markera & Zooma (Brush-zoom + Minimap):** Håll nere musknappen och dra över valfri del av grafen för att markera ett tidsutsnitt (med live-visning av utsnittets snittpris) och zooma in steglöst. Vid långa perioder ritas en mjuk, tonad ytkurva som automatiskt övergår till individuella färgkodade 15-minutersstaplar när du zoomar in! Inkluderar zoom-knappar (`🔍＋`/`🔍－`), panorering (`◀`/`▶`), dubbelklick för att återställa samt en klickbar **minimap-tidslinje** under grafen.
  * **Lägsta kvart, Medelpris & Högsta kvart:** Tydliga statistikrutor med exakt klockslag när lägsta respektive högsta kvartspris inträffar.
  * **Snabbväxling direkt i kortet:** Växla mellan **`öre/kWh`** och **`SEK/kWh`**, **`Inkl. moms (25 %)`** och **`Exkl. moms`** samt **`Spotpris`** och **`+ Påslag`**.
  * **Billigaste timfönster (`Av` / `2h` / `3h` / `4h` / `5h` / `6h`):** Markerar periodens billigaste sammanhängande tidsblock med grönt band i grafen, klockslag och snittpris.
  * **Fullständig visuell kortredigerare:** Ställ in alla förvalda standardlägen (`default_*`) och dölj valfria knappar eller sektioner (`show_*`) direkt i Home Assistants UI.
* **13 dedikerade sensorer:**
  * Kvartsprissensorer uppdateras exakt vid varje kvartsskifte (`xx:00`, `xx:15`, `xx:30`, `xx:45`).
  * Samtliga prissensorer finns både **exklusive moms** och **inklusive 25 % moms** (`× 1,25` på hela beloppet), i både **öre/kWh** och **SEK/kWh**.
  * Dedikerad sensor för **Dagens snittpris i öre/kWh** som beräknas direkt vid prisnedladdning.
* **Öppen datakälla & noll paketberoenden:** Hämtar prisdata asynkront från [Elpriset just nu](https://www.elprisetjustnu.se) via Home Assistants delade `aiohttp`-session.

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

## Konfiguration av Integrationen

All grundkonfiguration sker i Home Assistants användargränssnitt:

1. Gå till **Inställningar** -> **Enheter & Tjänster**.
2. Klicka på **Lägg till integrering** nere till höger.
3. Sök efter **Elpris Kvart**.
4. Fyll i:
   * **Elområde:** `SE1`, `SE2`, `SE3` eller `SE4`.
   * **Elpåslag (öre/kWh):** Ditt påslag i öre per kWh exkl. moms (t.ex. `12.50`).

### Ändra påslag i efterhand
1. Gå till **Inställningar** -> **Enheter & Tjänster** -> **Elpris Kvart**.
2. Klicka på **Konfigurera**.
3. Ange nytt påslag i öre/kWh och spara – integrationen laddas om automatiskt med det nya värdet.

---

## Använda Dashboard-kortet (`custom:elpris-kvart-card`)

När integrationen är konfigurerad registreras dashboard-kortet **automatiskt** i Home Assistant:

1. Öppna din dashboard och klicka på **Redigera** (pennan uppe till höger).
2. Klicka på **Lägg till kort** och sök efter **Elpris Kvart – Prisgraf & Analys**.
3. Anpassa förvalda lägen (enhet, moms, påslag, gårdagens kurva, startvy, billigaste timfönster) samt vilka knappar som ska vara synliga direkt i den visuella editorn, och klicka på **Spara**.

### Alla konfigurationsalternativ (Visuell Editor & YAML)

| Nyckel | Typ | Standard | Beskrivning |
| :--- | :--- | :--- | :--- |
| `title` | `string` | `""` (auto) | Egen rubrik. Om tom visas `Elpris Kvart · <SE-område>`. |
| `price_area` | `string` | `""` (auto) | Elområde (`SE1`–`SE4`). Väljer automatiskt första konfigurerade om tom. |
| `default_unit` | `"ore"` \| `"sek"` | `"ore"` | Förvald enhet när kortet laddas (`öre/kWh` eller `SEK/kWh`). |
| `default_include_vat` | `boolean` | `true` | Förvalt läge för 25 % moms vid start. |
| `default_include_surcharge` | `boolean` | `false` | Förvalt läge för elpåslag (`+ Påslag`) vid start. |
| `default_show_yesterday` | `boolean` | `true` | Förvalt om gårdagens elpriser ritas in som grå kurva. |
| `default_view_mode` | `"day"` \| `"48h"` \| `"7d"` \| `"period"` | `"day"` | Förvald vy vid start (`Idag`, `48h`, `7 dagar` eller `Period`). |
| `default_period_days` | `3 \| 7 \| 14 \| 30` | `7` | Förvald periodlängd i dygn när `Period`-vyn öppnas. |
| `default_cheapest_window` | `0 \| 2 \| 3 \| 4 \| 5 \| 6` | `0` | Förvalt billigaste timfönster (`0` = Av, eller `2`–`6` timmar). |
| `show_header_live` | `boolean` | `true` | Visa/dölj aktuellt pris och nästa kvarts trend i toppen. |
| `show_history_controls` | `boolean` | `true` | Visa/dölj datumväljare och historikpilar (`◀` / `▶`). |
| `show_view_selector` | `boolean` | `true` | Visa/dölj vyknapparna (`Idag` / `Imorgon` / `48h` / `7 dagar` / `Period`). |
| `show_zoom_controls` | `boolean` | `true` | Visa/dölj zoom-verktyg (`🔍＋`/`🔍－`) och minimap-tidslinje under grafen. |
| `show_unit_toggle` | `boolean` | `true` | Visa/dölj enhetsknappen (`öre/kWh` ↔ `SEK/kWh`). |
| `show_vat_toggle` | `boolean` | `true` | Visa/dölj momsknappen (`Inkl. moms` / `Exkl. moms`). |
| `show_surcharge_toggle` | `boolean` | `true` | Visa/dölj påslagsknappen (`+ Påslag`). |
| `show_yesterday_toggle` | `boolean` | `true` | Visa/dölj knappen `Gårdagen (grå)`. |
| `show_stats_cards` | `boolean` | `true` | Visa/dölj rutorna för Lägsta kvart, Medelpris och Högsta kvart. |
| `show_cheapest_window` | `boolean` | `true` | Visa/dölj raden för billigaste timfönster (`Av` / `2h`–`6h`). |

#### Exempel 1: Komplett kort i YAML
```yaml
type: custom:elpris-kvart-card
price_area: SE3
default_unit: ore
default_include_vat: true
default_include_surcharge: true
default_show_yesterday: true
default_view_mode: day
default_cheapest_window: 3
```

#### Exempel 2: Avskalat kort (alltid SEK/kWh inkl. moms & påslag, dolda filterknappar)
```yaml
type: custom:elpris-kvart-card
title: Elpris Hemma
default_unit: sek
default_include_vat: true
default_include_surcharge: true
default_show_yesterday: true
default_cheapest_window: 4
show_unit_toggle: false
show_vat_toggle: false
show_surcharge_toggle: false
show_yesterday_toggle: false
```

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

### Extra attribut på sensorerna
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

### Datahämtning, snittberäkning, LRU-historik och WebSocket-API
Integrationen använder `ElprisDataUpdateCoordinator` (lagrad typat i `entry.runtime_data`) mot `https://www.elprisetjustnu.se/api/v1/prices/{ÅÅÅÅ}/{MM-DD}_{ELOMRÅDE}.json`:
* Koordinatorn hämtar dagens prislista och beräknar **omedelbart** dygnsmedelpriset i öre/kWh.
* Efter kl. 14:00 lokal tid hämtas morgondagens prislista (med 30 minuters återförsök om publiceringen är försenad).
* För dashboard-kortet tillhandahåller integrationen fyra asynkrona WebSocket-kommandon (`elpris_kvart/config_info`, `elpris_kvart/get_day_prices`, `elpris_kvart/get_period_summary` och `elpris_kvart/get_range_prices`) backade av en minnessnål LRU-cache (upp till 90 dygn) så att historikbläddring och periodzoom sker blixtsnabbt utan att fylla Home Assistants databas.
* Kortets JavaScript-modul serveras via `StaticPathConfig` (`/elpris_kvart/elpris-kvart-card.js`) och laddas automatiskt i frontend via `add_extra_js_url`.

### Felsökning och debug-loggning
För utökad felsökning i `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.elpris_kvart: debug
```
