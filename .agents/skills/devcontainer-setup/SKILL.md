---
# Version: 2026-12-06 - Skill för Dev Container-miljö, repo-import, symlänkning, .venv och manuell start av Home Assistant Core
name: devcontainer-setup
description: Komplett guide och standardflöde för att arbeta i Home Assistant Dev Containern: katalogstruktur, importera/klona custom integration-repon till /workspaces/<repo_namn>, symlänka till homeassistcore, sätta upp isolerad .venv med uv/pip samt starta Home Assistant Core manuellt via ha-venv.
---

# Home Assistant Dev Container & Custom Integrations

Använd denna skill när du eller användaren ska:
- Förstå eller felsöka katalogstrukturen och Python-miljöerna i Dev Containern.
- Hämta, klona eller konfigurera ett nytt custom integration-repo från GitHub.
- Symlänka en integration för live-testning i Home Assistant Core.
- Skapa eller reparera repots lokala `.venv` för `pytest`, `ruff` och `mypy`.
- Starta Home Assistant Core manuellt från terminalen.

---

## 1. Miljööversikt i Dev Containern

Utvecklingsmiljön körs i en Home Assistant Core Dev Container under Linux med följande katalogstruktur:

- **Home Assistant Core-källkod:** `/workspaces/homeassistcore`
- **Konfigurationsmapp för Home Assistant:** `/workspaces/homeassistcore/config`
- **Home Assistant Cores virtuella Python-miljö (`ha-venv`):** `/home/vscode/.local/ha-venv` (visas som `(ha-venv)` i terminalen för `homeassistcore`)
- **Fristående Custom Integrations (HACS-repon):** Ligger som separata, isolerade Git-repon direkt under `/workspaces/<repo_namn>`

### Kritisk arkitekturregel
- **Klona ALDRIG** ett helt HACS- eller custom integration-repo direkt in i `/workspaces/homeassistcore/config/custom_components/`. Det placerar `manifest.json` på fel mappdjup, blandar ihop två separata Git-träd och förorenar kontexten med hela Home Assistant Core.
- **Blanda ALDRIG Python-miljöer:**
  - Komponentens test- och lintverktyg (`pytest`, `ruff`, `mypy`) ska köras i repots egen lokala `.venv` (`/workspaces/<repo_namn>/.venv/bin/`).
  - Home Assistant Core (`hass`) och `hassfest` ska köras i containerns `ha-venv` (`/home/vscode/.local/ha-venv/bin/`).

---

## 2. Standardflöde: Importera och konfigurera ett Custom Integration-repo

När användaren ber dig hämta, klona eller förbereda ett custom integration-repo från GitHub, utför alltid dessa fyra steg i ordning:

### Steg 1: Klona repot till `/workspaces/<repo_namn>`
Säkerställ rättigheter på `/workspaces` och klona repot utanför `homeassistcore`:

```bash
sudo mkdir -p /workspaces && sudo chown vscode:vscode /workspaces
git clone <GIT_URL> /workspaces/<repo_namn>
```

Om `/workspaces/<repo_namn>` redan existerar: gå in i mappen, kontrollera `git status` och uppdatera med `git pull` om arbetskatalogen är ren.

### Steg 2: Symlänka integrationen till Home Assistant Core
Skapa en symbolisk länk från repots inre domänmapp till `homeassistcore/config/custom_components/` så att integrationen kan provköras live i Dev Containerns Home Assistant-instans:

```bash
mkdir -p /workspaces/homeassistcore/config/custom_components
for d in /workspaces/<repo_namn>/custom_components/*/; do
  ln -sfn "${d%/}" "/workspaces/homeassistcore/config/custom_components/$(basename "$d")"
done
```

Verifiera att länken pekar rätt:

```bash
ls -l /workspaces/homeassistcore/config/custom_components/<domän>/manifest.json
```

### Steg 3: Växla aktiv arbetsyta i VS Code
För att isolera Explorer, Git-panelen och agentkontexten till det aktuella repot:

- **Byt arbetsyta i nuvarande VS Code-fönster:**
  ```bash
  code -r /workspaces/<repo_namn>
  ```
- **Öppna i ett nytt parallellt VS Code-fönster** (om ett annat fönster redan arbetar):
  ```bash
  code -n /workspaces/<repo_namn>
  ```

### Steg 4: Skapa isolerad virtuell miljö (`.venv`) i repot
Installera **aldrig** testberoenden för en custom integration i containerns `(ha-venv)`. Skapa alltid en lokal `.venv` i repots rotmapp:

```bash
cd /workspaces/<repo_namn>
uv venv .venv
source .venv/bin/activate
uv pip install pytest-homeassistant-custom-component ruff mypy
if [ -f requirements_test.txt ]; then uv pip install -r requirements_test.txt; fi
if [ -f requirements.txt ]; then uv pip install -r requirements.txt; fi
```

- Om `uv` saknas i miljön, använd `python3 -m venv .venv` och `pip install`.
- Peka VS Codes Python-tolk på `./.venv/bin/python` (`Python: Select Interpreter`).
- Kör alltid `pytest`, `ruff` och `mypy` explicit via `/workspaces/<repo_namn>/.venv/bin/` (eller `./.venv/bin/`).

---

## 3. Starta Home Assistant Core manuellt (när `Tasks -> Home Assistant` saknas)

Valen under `Tasks -> Run Task -> Home Assistant` definieras i `/workspaces/homeassistcore/.vscode/tasks.json` och saknas om inget User Task är konfigurerat när ett fristående repo under `/workspaces/<repo_namn>` är öppet.

Starta då Home Assistant Core direkt via terminalen mot `/workspaces/homeassistcore/config` med containerns `(ha-venv)` (använd **aldrig** komponentens lokala test-`.venv` för att starta `hass`):

### Alternativ A: Om terminalprompten redan står i `(ha-venv)`
```bash
hass -c /workspaces/homeassistcore/config
```

### Alternativ B: Om terminalen står i ett komponentrepo eller har lokal `(.venv)` aktiv
Anropa binären i `ha-venv` direkt (fungerar oavsett aktuell mapp och aktiv virtuell miljö):

```bash
/home/vscode/.local/ha-venv/bin/hass -c /workspaces/homeassistcore/config
```

Alternativt genom att växla aktiv miljö i skalet först:

```bash
deactivate 2>/dev/null || true
source /home/vscode/.local/ha-venv/bin/activate
cd /workspaces/homeassistcore
hass -c /workspaces/homeassistcore/config
```
