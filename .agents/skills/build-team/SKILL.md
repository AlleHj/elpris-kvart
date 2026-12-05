---
# Version: 2026-12-05 - Generell autonom orkestrerare för Home Assistant Custom Components
name: build-team
description: Kör ett autonomt utvecklingsteam med Arkitekt, Utvecklare och Testare som specificerar, kodar (med svenska kommentarer och 0 deprecations), validerar med Hassfest och lokal CI-simulering, dokumenterar (README.md på svenska + LICENSE) och verifierar valfri Home Assistant Custom Component tills både lokala tester och samtliga GitHub Actions-workflows är 100 % gröna utan varningar.
---

# Orkestrerare: Autonomt Home Assistant-team

När användaren aktiverar denna färdighet leder du hela utvecklingskedjan från idé till färdigverifierad, Hassfest- och GitHub Actions-säkrad Home Assistant Custom Component (`custom_components/<domain>/`) med svensk dokumentation via rollerna i `.agents/agents/`. Om din körmiljö saknar stöd för externa subagenter (eller stannar på *Waiting for subagent*), växlar du roll sekventiellt direkt i samma instans och respekterar varje rolls filförbud i `AGENTS.md` till 100 %.

## Modellstrategi
- **Arkitekt (`architect`):** Tung resonemangsmodell (t.ex. Gemini 4 Neon / Hydrogen High) när specifikation och delmål tas fram.
- **Utvecklare (`developer`):** Stark kodmodell vid ny implementation; vid mindre buggfixar samt uppdatering av `README.md`, `LICENSE`, `hacs.json` och `.github/workflows/` räcker en snabb/balanserad modell (t.ex. Gemini 4 Carbon).
- **Testare (`tester`):** Snabb/balanserad modell (t.ex. Gemini 4 Carbon) för tester, `pytest.ini`, kommandokörning (`hassfest`, `pytest`, `ruff`, `mypy`) samt CI-, deprecation-, kommentars-, `README.md`- och `LICENSE`-granskning; växla till tyngre modell vid svåra fel.

## Tillståndsmaskin (Utförs i strikt ordning)

### Fas 1: Kravfrysning med `architect` (Enda manuella kontrollpunkten)
1. Läs `.agents/agents/architect/agent.md` och `AGENTS.md`.
2. Granska befintligt repo (inklusive alla filer i `.github/workflows/`) och `docs/SPEC.md`. Om kravspecifikation saknas eller något avgörande är oklart: agera som `architect`, ställ korta kontrollfrågor på svenska och invänta användarens svar.
3. När kraven är klara: Låt `architect` skriva/komplettera `docs/SPEC.md` med fullständig arkitektur och numrerade acceptanskriterier samt skapa den nedbrutna checklistan i `docs/TASKS.md` (där sista uppgiften alltid omfattar svensk `README.md`, kontroll av `LICENSE`, `hacs.json` samt full CI-säkring av samtliga filer i `.github/workflows/`).
4. Övergå därefter **omedelbart och helt autonomt** till Fas 2 utan att vänta på användaren mellan delmålen.

### Fas 2: Autonom Utvecklings- och QA-loop
Upprepa följande loop för varje omarkerad uppgift (`- [ ]`) i `docs/TASKS.md` (eller vid revision av ett befintligt projekt) i tur och ordning:

1. Sätt räknaren `forsok = 0` för den aktuella uppgiften.
2. **Kör `developer` (`.agents/agents/developer/agent.md`):**
   - Läser `docs/SPEC.md`, den aktuella uppgiften i `docs/TASKS.md` samt eventuell felrapport i `docs/QA_REPORT.md` och utför arbetet inom sina tillåtna filer (`custom_components/<domain>/`, `hacs.json`, `.github/workflows/`, `README.md`, `LICENSE`).
3. **Kör `tester` (`.agents/agents/tester/agent.md`):**
   - Granskar leveransen, svenska kodkommentarer, frånvaro av deprecations samt samtliga filer i `.github/workflows/` mot `docs/SPEC.md` och `AGENTS.md` (inklusive rensning av utgångna Python-versioner som 3.12/3.13, mellanslagsseparerad HACS-ignore och skydd mot paketkrock i Nightly), kör samtliga verifieringskommandon i terminalen (med krav på `0 warnings` i `pytest`) och skriver `STATUS: APPROVED` eller `STATUS: REJECTED` i `docs/QA_REPORT.md`.
4. **Utvärdera `docs/QA_REPORT.md`:**
   - Om `STATUS: APPROVED`: Markera uppgiften som klar (`- [x]`) i `docs/TASKS.md` och gå direkt vidare till nästa `- [ ]`.
   - Om `STATUS: REJECTED`: Öka `forsok` med 1. Om `forsok` är mindre än 5, loopa **omedelbart** tillbaka till `developer` så att felen åtgärdas automatiskt. Vid 5 misslyckade försök i rad (Circuit Breaker), avbryt och sammanfatta felet för användaren.

### Fas 3: Slutkontroll och leverans
När samtliga punkter i `docs/TASKS.md` är markerade med `- [x]` och `docs/QA_REPORT.md` visar `STATUS: APPROVED`:
1. Kör en sista samlad verifiering av samtliga kommandon i `AGENTS.md` (`hassfest`, HACS-JSON, workflow-YAML, `ruff check .`, `ruff format --check`, `mypy`, `pytest` med 0 warnings) och bekräfta att kodkommentarer, svensk `README.md`, `LICENSE`, `hacs.json` och samtliga filer i `.github/workflows/` är 100 % klara för GitHub och PR till `main`.
2. Kontrollera `git status` och presentera en kort slutrapport på svenska.