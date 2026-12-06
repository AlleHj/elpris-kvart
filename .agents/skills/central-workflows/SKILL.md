---
# Version: 2026-12-06 - Detaljerad referensskill för centralstyrningen i AlleHj/ha-workflows
name: central-workflows
description: Komplett teknisk referens för hur det centraliserade kontrollrepot AlleHj/ha-workflows fungerar: Hub & Spoke-arkitektur, distribute.yaml, create_repo.yml, setup_*.sh, rulesets, secrets, generate_dashboard.py samt alla centrala workflow-mallar (ci.yaml, next.yaml, auto-bump-patch.yaml, create-release.yaml).
---

# Centralstyrning: `AlleHj/ha-workflows` (Control Tower)

Använd denna skill när användaren eller en agent frågar om **hur centralstyrningen fungerar**, varför filer i `.github/`, `.agents/` eller roten inte får ändras lokalt, hur nya repon skapas, hur GitHub-inställningar/rulesets tvingas igenom eller hur CI/release-workflows fungerar i detalj.

---

## 1. Arkitektur: Hub & Spoke

- **Hub (Kontrolltorn):** `AlleHj/ha-workflows`
- **Spokes (Målrepon):** Alla repon listade i `repos.json` (t.ex. `AlleHj/elpris-kvart`, `AlleHj/knx_doubleclick`, `AlleHj/linux_updates`, `AlleHj/mail_agent`, `AlleHj/power_cost_tracker`, `AlleHj/smart_ev_charging`, `AlleHj/varmegolv_kontroll`).
- **Grundprincip:** Inga lokala ändringar får göras i centralt distribuerade filer i målrepona (`.github/`, `.agents/`, `AGENTS.md`, `HelpAgents.md`, `DEVELOPMENT.md`, `LICENSE`, `pytest.ini`, `.gitignore`). Nästa körning av `distribute.yaml` skriver över dem. Alla ändringar i dessa måste göras i `AlleHj/ha-workflows`.

### Katalogstruktur i `AlleHj/ha-workflows`
- `.github/workflows/distribute.yaml` – Huvudmotorn som synkar filer, secrets och GitHub-inställningar till alla repon i `repos.json`.
- `.github/workflows/create_repo.yml` – Skapar och konfigurerar ett helt nytt custom integration-repo från `repo_template/`.
- `repos.json` – JSON-array med `"<owner>/<repo>"` för alla anslutna repon.
- `common_files/` – Filer (inklusive dolda filer/mappar som `.agents/` och `.gitignore`) som kopieras rakt till roten av varje målrepo.
- `templates/.github/` – `CODEOWNERS` (`* @AlleHj`) och `workflows/*.yaml` som synkas till målreponas `.github/`.
- `repo_template/` – Startmall som bara används en gång när ett nytt repo skapas via `create_repo.yml` (`README.md`, `hacs.json`, `custom_components/elpris_kvart/...`, `tests/`).
- `setup_meta.sh`, `setup_permissions.sh`, `setup_rulesets.sh` – API-skript som körs av `distribute.yaml` via `gh`. (`setup_repo_settings.sh` är en fristående motsvarighet som kör alla tre stegen manuellt.)
- `generate_dashboard.py` – Uppdaterar statustabellen i profil-repot `AlleHj/AlleHj` (`README.md`).

---

## 2. `distribute.yaml` – Så rullas allt ut

- **Workflow-namn:** `Distribute Workflows`
- **Triggers:** `workflow_dispatch` eller `push` som ändrar `templates/**`, `common_files/**`, `repos.json`, `*.sh` eller `.github/workflows/distribute.yaml`.
- **Concurrency:** `group: distribute-workflows`, `cancel-in-progress: false` (körningar köas, avbryts aldrig mitt i).
- **Jobb 1 (`get-repos`):** Läser `repos.json` med `jq -c .` och skickar ut listan som JSON-output till en parallell matris (`fail-fast: false`).
- **Jobb 2 (`distribute` – körs parallellt för varje repo i `repos.json`):**
  1. **Checkout & Miljövariabler:** Checkar ut `AlleHj/ha-workflows` (med `PAT_TOKEN`) till undermappen `ha-workflows/`, skapar `SAFE_REPO` (mellanslag -> `-`), `OWNER`, `REPO_NAME`, och kör `chmod +x ha-workflows/*.sh`.
  2. **Synka Secrets:**
     - Sätter alltid `PAT_TOKEN` i målrepot via `gh secret set PAT_TOKEN --repo "$SAFE_REPO"`.
     - Sätter `GEMINI_API_KEY` om den finns definierad i `ha-workflows`.
  3. **Steg 1 – Metadata (`setup_meta.sh "$OWNER" "$REPO_NAME" ""`):**
     - Hämtar befintlig repo-beskrivning (fallback `"Home Assistant Custom Component"`).
     - Byter namn på branch `master` -> `main` (om den finns) och sätter `main` som default branch.
     - Patchar `/repos/$OWNER/$REPO` med `homepage`, `allow_squash_merge: true`, `allow_merge_commit: false`, `allow_rebase_merge: false`, `delete_branch_on_merge: true`.
     - Lägger till topics: `home-assistant`, `custom-component`, `hacs`, `python`.
  4. **Steg 2 – Rättigheter (`setup_permissions.sh "$OWNER" "$REPO_NAME"`):**
     - `PUT /repos/$OWNER/$REPO/actions/permissions/workflow` med `default_workflow_permissions: "write"` och `can_approve_pull_request_reviews: true`.
  5. **Steg 3 – Rulesets (`setup_rulesets.sh "$OWNER" "$REPO_NAME"`):**
     - Tar bort eventuellt befintligt ruleset med namnet `"Protect Main Branch"` och skapar det på nytt för `refs/heads/main`:
       - `bypass_actors`: `actor_id: 5` (`RepositoryRole`, dvs. Admin) med `bypass_mode: "always"`.
       - Regler: `deletion`, `non_fast_forward`, `pull_request` (0 krävda godkännanden, `require_code_owner_review: true`, `allowed_merge_methods: ["squash"]`), samt `required_status_checks` (`strict_required_status_checks_policy: false`, `integration_id: 15368` = GitHub Actions) med **exakta statusnamn**:
         1. `"Validate & Package"`
         2. `"Lint Code (Ruff)"`
         3. `"Test Current (Stable) (3.14)"`
  6. **Steg 4 – Synka filer & pusha:**
     - Klonar målrepot till `target_repo/`.
     - **Del 1 (`common_files/`):** Kopierar `cp -a ha-workflows/common_files/. target_repo/` (inkl. dolda filer som `.agents/` och `.gitignore`). För varje fil i `common_files/` ersätts `elpris_kvart` med `COMPONENT_NAME` (`REPO_NAME` med `-` -> `_`).
     - **Del 2 (`templates/.github/`):** Kör `rsync -a --delete ha-workflows/templates/.github/workflows/ target_repo/.github/workflows/` (tar alltså även bort gamla workflows som inte längre finns i `templates/`) och kopierar `CODEOWNERS`. Ersätter `COMPONENT: custom_component` med `COMPONENT: $COMPONENT_NAME` i alla `*.yaml`/`*.yml`.
     - **Del 3 (Commit & Push):** Kör `git add -A` och om det finns ändringar: `git commit -m "chore: sync common files & workflows [skip ci]"` och `git push origin HEAD`. (`[skip ci]` gör att CI/auto-bump inte triggas i onödan.)

---

## 3. `create_repo.yml` – Skapa nya integrationsrepon

- **Trigger:** `workflow_dispatch` med två obligatoriska inputs: `repo_name` (t.ex. `my_sensor`) och `integration_name` (t.ex. `My Sensor`).
- **Namnkonventioner:**
  - `REPO_SLUG` (kebab-case, gemener, mellanslag -> `-`): används för GitHub-repots namn och URL.
  - `COMPONENT_ID` (snake_case, gemener, mellanslag och `-` -> `_`): används för Python-mappen `custom_components/<COMPONENT_ID>` och `manifest.json`.
- **Flöde:**
  1. `gh repo create "$REPO_SLUG" --public --clone` (skapar publikt repo och klonar det).
  2. Kopierar `../repo_template/.` in i det nya repot.
  3. Ersätter `elpris_kvart` -> `$COMPONENT_ID` och `[integration_name]` -> `$INTEGRATION_NAME_INPUT` i både filinnehåll och fil-/mappnamn (utom `.git/`).
  4. Committar `"Initial commit from template"` och pushar till `main`.
  5. Lägger till `"<owner>/$REPO_SLUG"` i `repos.json` (unikt och sorterat med `jq`) och pushar till `ha-workflows`.
  6. Klonar `AlleHj/AlleHj`, kör `python generate_dashboard.py profile_repo_temp/README.md` (som bygger en Markdown-tabell med `CI/CD (Current)`- och `Test Next (Dev)`-badges mellan `<!-- START_TABLE -->` och `<!-- END_TABLE -->` sorterad alfabetiskt från `repos.json`), och pushar med `[skip ci]`.
  7. Triggar `gh workflow run "Distribute Workflows"` så att det nya repot direkt får alla `common_files/`, workflows, secrets och rulesets.

---

## 4. De centrala workflow-mallarna (`templates/.github/workflows/`)

Alla körs med `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24: "true"`, `actions/checkout@v6`, `actions/setup-python@v6` (Python `"3.14"`) och `actions/upload-artifact@v7`:

1. **`ci.yaml` (`CI (Test Current & Next)`):**
   - **Triggas på:** `push` och `pull_request` mot `main`/`master`, samt `workflow_dispatch`.
   - **`validate` (`Validate & Package`):** Kör `home-assistant/actions/hassfest@master`, `hacs/action@main` (`category: integration`, `ignore: brands integration_categories`), läser version från `manifest.json`, zippar `custom_components/<COMPONENT>` och laddar upp artifact (7 dagar).
   - **`lint` (`Lint Code (Ruff)`):** Installerar `ruff` på Python 3.14 och kör `ruff check . --output-format=github`.
   - **`test-current` (`Test Current (Stable)`):** Kräver `[validate, lint]`, matris `python-version: ["3.14"]` (vilket ger det exakta check-namnet `Test Current (Stable) (3.14)` som rulesetet kräver). Installerar `pytest`, `pytest-cov`, `pytest-homeassistant-custom-component`, `mypy`, uppgraderar `homeassistant` + ev. `requirements_test.txt` / `requirements.txt`. Skriver en `sitecustomize.py`-shim (`httpx2`, `probatio.compat`, `homeassistant.components.logger._clear_logger_overwrites`) för kompatibilitet med ny HA. Kör `mypy --explicit-package-bases "custom_components/${{ env.COMPONENT }}"` **endast om `pyproject.toml` finns**, och kör sedan `pytest tests -v` (eller `custom_components/${{ env.COMPONENT }}/tests`).
   - **`test-next` (`Test Next (Dev/Future)`):** Kräver `[validate, lint]`. Installerar `libpcap-dev`, testberoenden och `git+https://github.com/home-assistant/core.git@dev --upgrade --force-reinstall`, lägger in samma `sitecustomize.py`-shim och kör villkorad `mypy` + `pytest`.

2. **`next.yaml` (`Test Next`):**
   - **Triggas på:** `workflow_dispatch` och nattlig `schedule` (`0 1 * * *` UTC).
   - Kör samma `validate`, `lint` och `test-next` (mot `home-assistant/core.git@dev`) för att tidigt upptäcka kommande ändringar i HA Core.

3. **`auto-bump-patch.yaml` (`Auto Bump Patch (z++)`):**
   - **Triggas på:** `workflow_dispatch` eller `push` till `main` som ändrar `custom_components/**`.
   - **Skyddsvillkor:** Körs *inte* om commit-meddelandet innehåller `skip-bump`, `Release` eller `skip ci`.
   - **Flöde:** Hittar första `manifest.json` under `custom_components/`, ökar `patch` med 1 (`z++`), uppdaterar `manifest.json` och eventuell versions-badge (`version-X.Y.Z-<färg>.svg`) i `README.md`, och pushar med `chore: bump version to X.Y.Z [skip ci]` via `PAT_TOKEN`.

4. **`create-release.yaml` (`Create Release (Special)`):**
   - **Triggas på:** Endast manuellt via `workflow_dispatch` (input `branch`, default `'main'`).
   - **Flöde:** Ökar `minor` med 1 och nollställer `patch` (`X.(Y+1).0`), uppdaterar `manifest.json` och badge i `README.md`, committar `"Release X.Y.0"` (vilket automatiskt hoppar över `auto-bump-patch.yaml`), zippar komponentmappen och skapar en GitHub Release med `gh release create ... --generate-notes` och zip-filen bifogad.

---

## 5. Secrets & Behörigheter
- **`PAT_TOKEN`** (Personal Access Token med `repo` och `workflow` scope) krävs i `AlleHj/ha-workflows` för att:
  - Skapa nya repon, ändra repo-inställningar, permissions och rulesets via `gh`.
  - Pusha synkade filer till andra repon och uppdatera `AlleHj/AlleHj`.
  - Synkas även ut till alla målrepon så att `auto-bump-patch.yaml` och `create-release.yaml` kan pusha trots branch protection.
- **`GEMINI_API_KEY`** synkas också automatiskt till alla målrepon om den finns i `ha-workflows`.
