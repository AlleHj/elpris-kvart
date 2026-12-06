# 🛠️ Utveckling & Testning

Denna guide hjälper dig att sätta upp utvecklingsmiljön, länka integrationen korrekt i VS Code Dev Container och köra testfall.

## 1. Sätt upp utvecklingsmiljön

Vi följer Home Assistants officiella struktur för utveckling. För instruktioner om hur du sätter upp en Dev Container eller lokal miljö, se:
🔗 [Home Assistant Development Environment](https://developers.home-assistant.io/docs/development_environment/)

---

## 2. Skapa isolerad virtuell miljö (`.venv`) i repot

Installera **aldrig** testberoenden för en custom integration i containerns `(ha-venv)`. Skapa alltid en lokal `.venv` i repots rotmapp (`/workspaces/elpris_kvart`):

```bash
cd /workspaces/elpris_kvart
uv venv .venv
source .venv/bin/activate
uv pip install pytest-homeassistant-custom-component ruff mypy
if [ -f requirements_test.txt ]; then uv pip install -r requirements_test.txt; fi
if [ -f requirements.txt ]; then uv pip install -r requirements.txt; fi
```

*(Om `uv` saknas i miljön, använd `python3 -m venv .venv` och `pip install`.)*

---

## 3. Länka integrationen (Symlink) & starta Home Assistant Core

Klona **aldrig** ett helt custom integration-repo direkt in i `/workspaces/homeassistcore/config/custom_components/`. Repot ska ligga under `/workspaces/elpris_kvart` och symlänkas in i Core.

**Namn på denna komponent:** `elpris_kvart`

### Skapa länk

```bash
mkdir -p /workspaces/homeassistcore/config/custom_components
ln -sfn /workspaces/elpris_kvart/custom_components/elpris_kvart /workspaces/homeassistcore/config/custom_components/elpris_kvart
```

### Ta bort länk (Avlänka)

Om du behöver ta bort kopplingen, använd `unlink`. Använd **INTE** `rm` på själva mappen, då det riskerar att radera källkoden.

```bash
unlink /workspaces/homeassistcore/config/custom_components/elpris_kvart
```

### Starta Home Assistant Core manuellt

Om `Tasks -> Run Task -> Home Assistant` saknas i VS Code, starta Home Assistant Core direkt via containerns `ha-venv` (använd **aldrig** repots lokala test-`.venv`):

```bash
/home/vscode/.local/ha-venv/bin/hass -c /workspaces/homeassistcore/config
```

---

## 4. Köra tester med Pytest

Vi använder `pytest` för att verifiera koden. Här är guiden för hur du kör specifika tester och använder flaggor.

### 🎯 Köra specifika tester

| Mål | Kommando |
| :--- | :--- |
| **Kör allt** | `pytest` |
| **Kör en fil** | `pytest tests/test_config_flow.py` |
| **Kör ett specifikt testfall** | `pytest tests/test_config_flow.py::test_flow_init` <br> *(Lägg till `::` följt av funktionens namn)* |
| **Filtrera på ord/namn** | `pytest -k "sensor"` <br> *(Kör alla tester som innehåller ordet "sensor")* |

### 🚩 Flaggor & Parametrar

Här är de mest användbara flaggorna för felsökning:

| Flagga | Funktion | Användning |
| :--- | :--- | :--- |
| `-v` | **Verbose** (Visar testnamn) | Se exakt vilka tester som körs och deras status (PASSED/FAILED). |
| `-s` | **Show output** (Visar `print()`) | Nödvändigt när du debuggar med `print("Värde:", x)`. Utan denna döljs all output. |
| `-k "namn"` | **Keyword** (Filtrerar) | Kör t.ex. bara tester som heter något med "update_failed": `pytest -k "update_failed"` |
| `-x` | **Exit first** (Stanna vid fel) | Stoppar körningen direkt vid första misslyckade testet. Sparar tid när många tester går sönder. |
| `--lf` | **Last failed** (Kör om failade) | Kör enbart de tester som misslyckades vid förra körningen. |
| `--pdb` | **Debugger** (Starta PDB) | Pausar koden och startar en interaktiv debugger i terminalen precis där kraschen sker. |

### Exempel på kombinationer

Kör endast tester som handlar om sensorer, visa utskrifter och stanna vid första felet:

```bash
pytest -v -s -x -k "sensor"
```

---

## 5. Kvalitetskontroll (Linting)

Innan du skapar en Pull Request bör du köra `ruff` för att hitta stilfel och potentiella buggar:

```bash
pip install ruff
ruff check .
```
