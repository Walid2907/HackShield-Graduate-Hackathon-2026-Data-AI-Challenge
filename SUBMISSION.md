# Checklist de rendu

## A remettre

- [x] depot lisible avec instructions d'installation ; (README.md, section "Notre prototype")
- [x] prototype executable sur au moins un dossier complet ; (`make run CLAIM=...`, les 4 cas + `sample`)
- [x] schema ou contrat de l'EvidenceStore ; (`contracts/evidence-store.schema.json`, `backend/vericlaim/schemas.py`)
- [x] au moins une decision avec citations verifiables ; (`results/example-decision.json`, verifie par `backend/tests/test_orchestrator.py`)
- [x] score de fraude et explication des signaux ; (`backend/vericlaim/fraud.py`, `docs/decisions.md` M6)
- [x] cas d'erreur ou de revue humaine ; (CLM-SYN-002 -> `human_review`, 5 `ErrorState` geres par l'orchestrateur)
- [x] evaluation avec protocole et chiffres ; (`make eval` -> `results/metrics.json` + `results/report.md`, dev-set declare explicitement)
- [x] limites, cout, latence et risques ; (`docs/limits.md`)
- [ ] presentation de 5 a 8 minutes ; (support pret : `docs/VeriClaim_Rapport.pdf`, `docs/demo-script.md`, `demo/vericlaim-demo.mp4` (~94s, plus court que 5-8 min) -- la soutenance en direct n'a pas encore eu lieu)
- [x] aucune donnee personnelle ni secret dans le depot. (verifie par `grep`, voir `docs/decisions.md` M16 ; `.env` jamais commite)

## Format de demonstration

1. Presenter le dossier entrant.
2. Montrer les sorties des specialistes.
3. Montrer l'EvidenceStore et les identifiants de preuves.
4. Afficher la decision, les citations et le score de fraude.
5. Executer un cas degrade et expliquer le comportement attendu.

## Questions de soutenance

- Quelle partie est deterministe et quelle partie est probabiliste ?
- Comment empechez-vous l'arbitre d'utiliser une piece brute ?
- Comment detectez-vous une citation inventee ?
- Quels cas doivent obligatoirement etre transmis a un humain ?
- Qu'avez-vous mesure, et quelles erreurs restent non mesurees ?