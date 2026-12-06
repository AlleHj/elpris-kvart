# 🤖 Så använder du agenterna i chatten

Nedan finns färdiga startprompter som du kan kopiera och klistra in i chatten beroende på vad du vill göra.

---

## 1. Ställa frågor eller få miljö-/setup-hjälp (`help`-agenten)
Använd denna när du vill **fråga** om hur Dev Containern, `.venv`/`ha-venv`, `ha-workflows` (centralstyrningen) eller agenterna fungerar – eller när du vill att den ska **klona, symlänka, sätta upp `.venv` eller starta Home Assistant Core**.

```text
Agera som `help`-agenten (`.agents/agents/help/agent.md`).
Läs `AGENTS.md`, `.agents/skills/devcontainer-setup/SKILL.md` och `.agents/skills/central-workflows/SKILL.md` innan du svarar.

Min fråga / uppgift:
[Skriv din fråga här, t.ex. "Klona och sätt upp repot https://github.com/AlleHj/... i Dev Containern" eller "Hur fungerar distribute.yaml och rulesets?"]
```

*(Tips: I verktyg som stödjer `@`-omnämnanden av agenter kan du också skriva `@help` följt av din fråga.)*

---

## 2. Utveckla, ändra eller fixa en integration (`build-team`)
Använd denna när du vill bygga nya funktioner, fixa buggar eller uppdatera kod, tester och dokumentation i `custom_components/`:

```text
Läs först AGENTS.md, .agents/skills/build-team/SKILL.md, .agents/skills/devcontainer-setup/SKILL.md och rollfilerna under .agents/agents/ (architect/agent.md, developer/agent.md och tester/agent.md).
Bekräfta kort vilka filer du läst och kör sedan arbetsflödet (`build-team`) enligt reglerna för följande uppgift:

[Beskriv uppgiften här]
```