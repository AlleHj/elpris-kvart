# Version: 2026-12-06 - Globala projektregler för Home Assistant Custom Components och AI-agenter (inkl. Dev Container-miljöregler)

## Projektöversikt och dynamisk domänidentifiering
Detta repo innehåller en Home Assistant Custom Component placerad under `custom_components/<domain>/`.
- Identifiera alltid aktivt `<domain>` genom att kontrollera mappnamnet under `custom_components/` eller domännamnet som anges i `docs/SPEC.md` / `manifest.json`.
- **Dev Container & Python-miljöer (Kritiskt):**
  - Fristående custom integration-repon ligger under `/workspaces/<repo_namn>` och symlänkas till `/workspaces/homeassistcore/config/custom_components/<domain>`. Klona **aldrig** ett repo direkt in i `/workspaces/homeassistcore/config/custom_components/`.
  - **Två separata miljöer:** Kör alltid `pytest`, `ruff` och `mypy` via repots lokala `./.venv/bin/` (installera aldrig testberoenden i `ha-venv`). Kör `hass` och `hassfest` via Home Assistant Cores `/home/vscode/.local/ha-venv/bin/`.
  - Se `.agents/skills/devcontainer-setup/SKILL.md` för fullständiga steg vid kloning, symlänkning, `.venv`-setup och manuell start av Home Assistant Core.
- Samtliga filer under `.github/` (inklusive `.github/workflows/`), `.agents/`, `AGENTS.md`, `HelpAgents.md`, `DEVELOPMENT.md`, `LICENSE`, `pytest.ini` och `.gitignore` distribueras centralt från `AlleHj/ha-workflows`. **Ingen agent får någonsin skapa, redigera eller döpa om filer under `.github/`!**

## Rollisolering, modellval och filbehörigheter
Arbetet utförs av tre specialiserade roller styrda av orkestreraren (`.agents/skills/build-team/SKILL.md`), samt en fristående supportagent (`help`):
- **Arkitekt (`.agents/agents/architect/agent.md`):** Äger `docs/SPEC.md` och skapar uppgifter i `docs/TASKS.md` (inklusive ett sista delmål för svensk `README.md` samt kontroll av `LICENSE` och `hacs.json`). Får **ALDRIG** skapa eller redigera filer i `custom_components/`, `tests/`, `.github/`, `README.md` eller `LICENSE`, och får **ALDRIG** lägga in uppgifter som innebär ändring av `.github/workflows/`. Rekommenderad modellnivå: tung resonemangsmodell (t.ex. Gemini 4 Neon / Hydrogen High) vid krav- och arkitekturarbete.
- **Utvecklare (`.agents/agents/developer/agent.md`):** Äger `custom_components/<domain>/`, `hacs.json`, `README.md` samt (endast om den saknas eller är felaktig) `LICENSE`. Får **ALDRIG** redigera `.github/` (inklusive `.github/workflows/`), `docs/SPEC.md`, `docs/TASKS.md`, `docs/QA_REPORT.md`, `pytest.ini` eller `tests/`. Rekommenderad modellnivå: stark kodmodell (t.ex. Gemini 4 Neon / Claude Sonnet 5.5) vid ny kod, snabb/balanserad modell (t.ex. Gemini 4 Carbon) vid mindre fixar och dokumentation.
- **Testare (`.agents/agents/tester/agent.md`):** Äger `tests/` och `docs/QA_REPORT.md` (samt vid absolut behov `pytest.ini`, men lägg lokala tredjepartsfilter i `tests/conftest.py` via `pytest_configure` så att centrala `pytest.ini` förblir orörd). Får **ALDRIG** redigera filer i `.github/` (inklusive `.github/workflows/`), `custom_components/`, `hacs.json`, `README.md`, `LICENSE` eller `docs/SPEC.md`. Rekommenderad modellnivå: snabb/balanserad modell (t.ex. Gemini 4 Carbon) för tester, `hassfest`/`pytest`/`ruff`/`mypy` samt verifiering av kodkommentarer, `README.md` och `LICENSE`; växla upp till tung modell vid svårfångade buggar.
- **Support (`help`, `.agents/agents/help/agent.md`):** Fristående hjälpagent för användaren som svarar på frågor om miljön och agenterna samt kan hjälpa till med repo-setup via `.agents/skills/devcontainer-setup/SKILL.md`. Får **ALDRIG** ändra `custom_components/`, `tests/`, `docs/` eller `.github/`.

## Tekniska krav för Home Assistant (2026-standard)
1. **Asynkron arkitektur:** All kod ska vara 100 % asynkron och fri från blockerande I/O i händelseloopen (`hass.async_add_executor_job` om synkrona bibliotek är oundvikliga). Använd `@callback` för synkrona tillstånds- och händelselyssnare.
2. **Runtime Data & Typning:** Använd strikt Python-typning och `entry.runtime_data` med en typad `type <Integration>ConfigEntry = ConfigEntry[...]` istället för otypade uppslagsverk i `hass.data[DOMAIN]`.
3. **Koordinering & Defensiv tillståndshantering:** Använd `DataUpdateCoordinator` vid pollning/API-anrop eller händelsestyrda lyssnare vid lokala beräkningar. Hantera alltid `STATE_UNAVAILABLE`, `STATE_UNKNOWN`, nätverksfel och icke-numeriska värden defensivt.
4. **Tillståndsåterställning & Livscykel:** Tillstånd som ska överleva omstart hanteras via `RestoreEntity` / `RestoreSensor`. Alla lyssnare och timers ska registreras med `entry.async_on_unload(...)` så att omladdning och borttagning städar upp utan minnesläckor.
5. **Entitets-, Tjänste- och HACS-standard (Hassfest-säkrad):**
   - Använd `_attr_has_entity_name = True`, korrekta `DeviceClass`, `StateClass`, `unique_id`, `DeviceInfo` samt fullständiga och synkroniserade språkfiler i `strings.json`, `translations/en.json` och `translations/sv.json`.
   - I `services.yaml` får `target:` ENDAST innehålla `entity:`-filter (aldrig `device:`-filter direkt på `target:`).
   - Lägg ALDRIG till `"categories"` i `manifest.json` (Hassfest förbjuder nyckeln i custom components).
   - Ange lägsta stödda Home Assistant-version (t.ex. `"homeassistant": "2026.10.0"` eller `"2026.11.0"`) i `hacs.json`.
6. **GitHub Actions & Centralt styrda Workflows (`.github/workflows/` får ALDRIG ändras):**
   - Alla filer under `.github/` och `.github/workflows/` hanteras och synkas **centralt** från `AlleHj/ha-workflows` och är hårt knutna till GitHub Branch Rulesets (med exakta obligatoriska jobbnamn som t.ex. `Lint Code (Ruff)`, `Validate & Package` och `Test Current (Stable)`).
   - **Absolut redigeringsförbud:** Ingen roll får skapa, ändra, formatera om, ta bort eller döpa om filer eller jobb i `.github/workflows/`.
   - **Skrivskyddad granskning och CI-kompatibilitet:** Läs `.github/workflows/` i skrivskyddat syfte så att alla kontroller som körs i GitHub Actions verifieras lokalt. Koden i `custom_components/<domain>/` och testerna i `tests/` ska skrivas så att de fungerar både lokalt i Dev Containern (`pytest_homeassistant` / HA `dev`) och i GitHub Actions (`pytest_homeassistant_custom_component` mot både Stable och Dev) utan att ändra workflow-filerna.
7. **Versionsstämpel & Svenska kodkommentarer:**
   - Varje Python-fil ska högst upp inledas med `# Version: YYYY-MM-DD - Kort beskrivning av ändring`.
   - Samtliga moduler, klasser, metoder och funktioner i Python-koden SKA ha tydliga docstrings (`"""..."""`) på **svenska** som förklarar vad funktionen gör, viktiga inparametrar och returvärden. Vid komplex logik SKA förklarande inline-kommentarer (`# ...`) på **svenska** skrivas.
8. **Slutdokumentation (`README.md`) & Licens (`LICENSE`):** `README.md` i projektroten ska vara skriven på svenska (vad komponenten är, hur den fungerar och vilka funktioner som finns) och `LICENSE` ska innehålla komplett `MIT License`-text, aktuellt årtal (t.ex. `2026`) och rättighetsinnehavare (`AlleHj`, eller det GitHub-namn som framgår av repot/manifestet). Om `LICENSE` redan är korrekt ska den lämnas orörd.
9. **Nolltolerans mot utfasad kod (Deprecations):**
   - Kod i `custom_components/` och `tests/` får ALDRIG använda utfasade (deprecated) funktioner, konstanter, klasser eller mönster i Python eller Home Assistant.
   - `pytest.ini` konfigurerar `filterwarnings` med `error` för `DeprecationWarning` och `PendingDeprecationWarning` i `custom_components\..*` och `tests\..*`.
   - `tests/conftest.py` SKA innehålla en `autouse`-fixtur som kontrollerar `caplog` efter varje test och fäller testet om Home Assistant loggat utfasningsvarningar (t.ex. `"Detected that custom integration"` eller utfasade konstanter/anrop kopplade till komponenten).
   - Externa varningar från tredjepartspaket i `site-packages` (t.ex. internt i HA Core) som verifierat INTE orsakas av komponentens egen kod ska filtreras riktat via `pytest_configure` i `tests/conftest.py` så att `pytest` körs med **0 warnings** utan att den centralt synkade `pytest.ini` behöver ändras.

## Obligatoriska verifieringskommandon i Dev Container (ska spegla GitHub Actions CI)
Kör alltid samtliga kommandon från projektets rotmapp (`/workspaces/<repo_namn>`) innan ett delmål godkänns (`./.venv/bin/` för komponentverktyg, `ha-venv` för `hassfest`):
- Kontroll att centrala workflow-filer är orörda:
  `git diff --exit-code -- .github/`
- Hassfest-validering (`manifest.json`, `services.yaml`, `strings.json`, `translations/`):
  `for d in "$PWD"/custom_components/*/; do (cd /workspaces/homeassistcore && /home/vscode/.local/ha-venv/bin/python3 -m script.hassfest --integration-path "${d%/}"); done`
- HACS- och JSON-strukturkontroll (`hacs.json` samt samtliga JSON-filer i komponenten):
  `./.venv/bin/python -c 'import json, pathlib; h=json.loads(pathlib.Path("hacs.json").read_text()); assert "name" in h; [json.loads(p.read_text()) for p in pathlib.Path("custom_components").rglob("*.json")]'`
- Linting av hela repot (exakt som CI): `./.venv/bin/ruff check .`
- Formateringskontroll: `./.venv/bin/ruff format --check custom_components/ tests/`
- Statisk typkontroll: `./.venv/bin/mypy custom_components/`
- Enhetstester och täckning (med krav på 0 warnings): `./.venv/bin/pytest tests/ -v --cov=custom_components --cov-report=term-missing`
