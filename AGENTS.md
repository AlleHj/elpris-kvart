# Version: 2026-12-05 - Globala projektregler för Home Assistant Custom Components och AI-agenter

## Projektöversikt och dynamisk domänidentifiering
Detta repo innehåller en Home Assistant Custom Component placerad under `custom_components/<domain>/`.
- Identifiera alltid aktivt `<domain>` genom att kontrollera mappnamnet under `custom_components/` eller domännamnet som anges i `docs/SPEC.md` / `manifest.json`.
- Utveckling och verifiering sker i en isolerad Home Assistant Dev Container med Home Assistant Core tillgängligt i `/workspaces/homeassistcore`.

## Rollisolering, modellval och filbehörigheter
Arbetet utförs av tre specialiserade roller styrda av orkestreraren (`.agents/skills/build-team/SKILL.md`):
- **Arkitekt (`.agents/agents/architect/agent.md`):** Äger `docs/SPEC.md` och skapar uppgifter i `docs/TASKS.md` (inklusive ett sista delmål för svensk `README.md`, kontroll av `LICENSE` samt kvalitetssäkring av `.github/workflows/`). Får ALDRIG skapa eller redigera filer i `custom_components/`, `tests/`, `.github/`, `README.md` eller `LICENSE`. Rekommenderad modellnivå: tung resonemangsmodell (t.ex. Gemini 4 Neon / Hydrogen High) vid krav- och arkitekturarbete.
- **Utvecklare (`.agents/agents/developer/agent.md`):** Äger `custom_components/<domain>/`, `hacs.json`, `.github/workflows/`, `README.md` samt `LICENSE`. Får ALDRIG redigera `docs/SPEC.md` eller `tests/`. Rekommenderad modellnivå: stark kodmodell (t.ex. Gemini 4 Neon / Claude Sonnet 5.5) vid ny kod, snabb/balanserad modell (t.ex. Gemini 4 Carbon) vid mindre fixar och dokumentation.
- **Testare (`.agents/agents/tester/agent.md`):** Äger `tests/`, `pytest.ini` och `docs/QA_REPORT.md`. Får ALDRIG redigera filer i `custom_components/`, `hacs.json`, `.github/workflows/`, `README.md`, `LICENSE` eller `docs/SPEC.md`. Rekommenderad modellnivå: snabb/balanserad modell (t.ex. Gemini 4 Carbon) för tester, `hassfest`/`pytest`/`ruff`/`mypy` samt verifiering av CI-workflows, kodkommentarer, `README.md` och `LICENSE`; växla upp till tung modell vid svårfångade buggar.

## Tekniska krav för Home Assistant (2026-standard)
1. **Asynkron arkitektur:** All kod ska vara 100 % asynkron och fri från blockerande I/O i händelseloopen (`hass.async_add_executor_job` om synkrona bibliotek är oundvikliga). Använd `@callback` för synkrona tillstånds- och händelselyssnare.
2. **Runtime Data & Typning:** Använd strikt Python-typning och `entry.runtime_data` med en typad `type <Integration>ConfigEntry = ConfigEntry[...]` istället för otypade uppslagsverk i `hass.data[DOMAIN]`.
3. **Koordinering & Defensiv tillståndshantering:** Använd `DataUpdateCoordinator` vid pollning/API-anrop eller händelsestyrda lyssnare vid lokala beräkningar. Hantera alltid `STATE_UNAVAILABLE`, `STATE_UNKNOWN`, nätverksfel och icke-numeriska värden defensivt.
4. **Tillståndsåterställning & Livscykel:** Tillstånd som ska överleva omstart hanteras via `RestoreEntity` / `RestoreSensor`. Alla lyssnare och timers ska registreras med `entry.async_on_unload(...)` så att omladdning och borttagning städar upp utan minnesläckor.
5. **Entitets-, Tjänste- och HACS-standard (Hassfest-säkrad):**
   - Använd `_attr_has_entity_name = True`, korrekta `DeviceClass`, `StateClass`, `unique_id`, `DeviceInfo` samt fullständiga och synkroniserade språkfiler i `strings.json`, `translations/en.json` och `translations/sv.json`.
   - I `services.yaml` får `target:` ENDAST innehålla `entity:`-filter (aldrig `device:`-filter direkt på `target:`).
   - Lägg ALDRIG till `"categories"` i `manifest.json` (Hassfest förbjuder nyckeln i custom components).
6. **GitHub Actions & CI-hygien (`.github/workflows/`):**
   Om `.github/workflows/` existerar i repot MÅSTE samtliga workflow-filer (både PR-workflows som `ci.yaml` och nattliga jobb som `next.yaml`) uppfylla följande så att GitHub Actions kör med 0 fel och 0 varningar:
   - **Endast stödda Python-versioner i CI-matriser:** Granska SAMTLIGA filer i `.github/workflows/`. Ta alltid bort utgångna Python-versioner (t.ex. `3.12` och `3.13`) som inte stöds av aktuell stabil Home Assistant (2026 kräver Python `3.14`), eftersom `pip` annars tyst nedgraderar `pytest-homeassistant-custom-component` till åratal gamla HA-versioner med utgångna API:er. Sätt även matchande lägsta HA-version (t.ex. `"homeassistant": "2026.10.0"`) i `hacs.json`.
   - **Rätt domän:** Eventuella miljövariabler (t.ex. `COMPONENT:`) ska matcha projektets faktiska `<domain>`.
   - **Node.js 24+-kompatibla actions:** Använd aldrig utfasade Node 20-actions (använd minst `actions/checkout@v6` och `actions/setup-python@v6`).
   - **HACS Action utan falska varningar:** Om `hacs/action` används ska mellanslagsseparerad syntax `ignore: brands integration_categories` anges (ALDRIG kommatecken, då HACS delar strängen på mellanslag).
   - **Ingen maskering av testfel:** Använd ALDRIG `continue-on-error: true` på teststeg och skriv ALDRIG `exit 0` direkt efter `pytest` i skriptblock om det kan dölja en felaktig exitkod.
   - **Kompatibilitet vid HA Dev/Nightly (`core.git@dev`):** Blanda ALDRIG `pytest-homeassistant-custom-component` (som är hårt låst till stabil HA-release och kraschar vid plugin-laddning mot `homeassistant@dev`) rakt av med `pip install git+https://github.com/home-assistant/core.git@dev`. Om ett jobb testar mot `core.git@dev` ska det antingen:
     a) klona `home-assistant/core.git` (`--depth 1 -b dev`), installera dess testberoenden och köra testerna med HA Cores egna `tests/conftest.py`-fixturer (utan `pytest-homeassistant-custom-component`), ELLER
     b) köra `pytest-homeassistant-custom-component` mot den stabila HA-version paketet självt installerar (för stabila tester), och vid `dev`-testning verifierat frikoppla/patcha inkompatibla interna HA-importer så att `pytest` startar och kör alla tester mot aktuell HA `dev`.
7. **Versionsstämpel & Svenska kodkommentarer:**
   - Varje Python-fil ska högst upp inledas med `# Version: YYYY-MM-DD - Kort beskrivning av ändring`.
   - Samtliga moduler, klasser, metoder och funktioner i Python-koden SKA ha tydliga docstrings (`"""..."""`) på **svenska** som förklarar vad funktionen gör, viktiga inparametrar och returvärden. Vid komplex logik SKA förklarande inline-kommentarer (`# ...`) på **svenska** skrivas.
8. **Slutdokumentation (`README.md`) & Licens (`LICENSE`):** `README.md` i projektroten ska vara skriven på svenska (vad komponenten är, hur den fungerar och vilka funktioner som finns) och `LICENSE` ska finnas med komplett `MIT License`-text, aktuellt årtal (t.ex. `2026`) och rättighetsinnehavare (`AlleHj`, eller det GitHub-namn som framgår av repot/manifestet).
9. **Nolltolerans mot utfasad kod (Deprecations):**
   - Kod i `custom_components/` och `tests/` får ALDRIG använda utfasade (deprecated) funktioner, konstanter, klasser eller mönster i Python eller Home Assistant.
   - `pytest.ini` SKA konfigurera `filterwarnings` med `error` för `DeprecationWarning` och `PendingDeprecationWarning` i `custom_components\..*` och `tests\..*`.
   - `tests/conftest.py` SKA innehålla en `autouse`-fixtur som kontrollerar `caplog` efter varje test och fäller testet om Home Assistant loggat utfasningsvarningar (t.ex. `"Detected that custom integration"` eller utfasade konstanter/anrop kopplade till komponenten).
   - Externa varningar från tredjepartspaket i `site-packages` (t.ex. `backoff` eller `HomeAssistantApplication` internt i HA Core) som verifierat INTE orsakas av komponentens egen kod ska filtreras riktat i `pytest.ini` så att `pytest` körs med **0 warnings**.

## Obligatoriska verifieringskommandon i Dev Container (ska spegla GitHub Actions CI)
Kör alltid samtliga kommandon från projektets rotmapp innan ett delmål godkänns:
- Hassfest-validering (`manifest.json`, `services.yaml`, `strings.json`, `translations/`):
  `for d in "$PWD"/custom_components/*/; do (cd /workspaces/homeassistcore && python3 -m script.hassfest --integration-path "${d%/}"); done`
- HACS- och JSON-strukturkontroll (`hacs.json` samt samtliga JSON-filer i komponenten):
  `python3 -c 'import json, pathlib; h=json.loads(pathlib.Path("hacs.json").read_text()); assert "name" in h; [json.loads(p.read_text()) for p in pathlib.Path("custom_components").rglob("*.json")]'`
- Workflow YAML-syntax (om `.github/workflows` finns):
  `python3 -c 'import yaml, pathlib; [yaml.safe_load(p.read_text()) for p in pathlib.Path(".github/workflows").glob("*.y*ml")]'`
- Linting av hela repot (exakt som CI): `ruff check .`
- Formateringskontroll: `ruff format --check custom_components/ tests/`
- Statisk typkontroll: `mypy custom_components/`
- Enhetstester och täckning (med krav på 0 warnings): `pytest tests/ -v --cov=custom_components --cov-report=term-missing`
