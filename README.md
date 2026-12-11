# VeriClaim Hackathon

VeriClaim est un prototype de tri et d'arbitrage de sinistres d'assurance. Le systeme recoit un dossier de sinistre automobile et produit une decision traceable, un score de risque de fraude et un projet de lettre.

Ce depot est le kit de depart des equipes. Il contient le sujet, le perimetre recommande, les contrats d'echange, un dossier de demonstration et la grille d'evaluation.

## Notre prototype : installer et lancer (niveau Advanced)

Implementation de cette equipe : `backend/vericlaim/` (package Python), niveau **Advanced**
du brief. Entierement deterministe cette session -- aucune cle API requise.

```bash
make install   # pip install -e .[dev] ; verifie que pydantic/jsonschema/pytest s'importent
make test      # pytest -- 104 tests (4 cas synthetiques, perturbations, arbitre aveugle, ...)
make lint      # ruff check backend eval
make run CLAIM=CLM-SYN-001   # execute un dossier complet, affiche la Decision en JSON
make eval      # ecrit results/metrics.json + results/report.md
```

`CLAIM` accepte `sample` (le dossier `data/sample-claim/`) ou l'un des 4 cas synthetiques
(`CLM-SYN-001` a `CLM-SYN-004`, voir la table dans `CLAUDE.md`). Chaque run ecrit sa decision
a l'ecran, sa lettre dans `results/letters/<claim_id>.txt` et sa trace dans
`runs/<claim_id>/trace.json`.

Pour le script de demonstration minute par minute : [docs/demo-script.md](docs/demo-script.md).
Pour les limites, le cout et la latence : [docs/limits.md](docs/limits.md).
Pour le detail de chaque choix technique : [docs/decisions.md](docs/decisions.md).

`make api` / `make web` affichent volontairement un message "non construit cette session"
(voir `docs/limits.md`) -- la commande de lancement de ce prototype est `make run`/`make eval`,
pas un serveur HTTP.

## Demarrage rapide (sujet du hackathon)

1. Lire [BRIEF.md](BRIEF.md), puis choisir un niveau d'ambition.
2. Prendre connaissance du contrat [contracts/evidence-store.schema.json](contracts/evidence-store.schema.json).
3. Executer la chaine sur [data/sample-claim](data/sample-claim/) -- voir la section
   ci-dessus pour les commandes reelles de cette equipe.
4. Mesurer le resultat avec [EVALUATION.md](EVALUATION.md).
5. Pour noter les equipes, suivre [EVALUATOR_GUIDE.md](EVALUATOR_GUIDE.md).
6. Completer [SUBMISSION.md](SUBMISSION.md) avant la soutenance.
7. Pour le workflow des branches et les acces directs, suivre [COLLABORATION.md](COLLABORATION.md).
8. Pour les resultats et metriques a fournir, suivre [RESULTS_EXPECTATIONS.md](RESULTS_EXPECTATIONS.md).

## Travail demande aux equipes

Construire un prototype qui transforme un dossier de sinistre automobile en decision exploitable et verifiable.

Le prototype doit au minimum :

- recevoir et valider un dossier de sinistre ;
- analyser au moins deux modalites, par exemple formulaire + image ou formulaire + document ;
- produire des conclusions structurees dans l'EvidenceStore ;
- rechercher les clauses pertinentes du contrat et citer les preuves utilisees ;
- calculer un score de risque de fraude avec des signaux explicables ;
- prendre une decision ou orienter le dossier vers une revue humaine ;
- gerer au moins un fichier manquant, une information contradictoire ou une sortie invalide ;
- fournir une demonstration, des tests et des mesures ;
- documenter les choix techniques, les limites, la latence et le cout estime.

Les equipes peuvent choisir le niveau de base, intermediaire ou avance decrit dans [BRIEF.md](BRIEF.md). Elles doivent privilegier une chaine complete et mesuree plutot qu'une couverture superficielle de toutes les modalites.

## Dataset principal recommande

Le projet recommande **VehiDE** pour l'analyse des dommages automobiles. Il contient environ 13 945 photos haute resolution et plus de 32 000 instances annotees. La page du dataset indique une licence Apache 2.0. Les instructions de telechargement reproductibles sont dans [data/vehide/README.md](data/vehide/README.md).

Les images ne sont pas incluses dans GitHub en raison de leur taille ; chaque equipe les telecharge localement.

Le pack de cas synthetiques inclut aussi des declarations, polices, clauses de contrat et resultats attendus pour tester le flux complet : [data/synthetic-dataset/README.md](data/synthetic-dataset/README.md).



## Principes non negociables

- Les donnees de demonstration sont synthetiques : ne jamais deposer de donnees personnelles reelles.
- L'arbitre ne lit que l'EvidenceStore, jamais les pieces brutes.
- Toute affirmation de decision doit citer un `evidence_id` existant.
- Une sortie invalide doit etre rejetee explicitement et rester observable.
- Les secrets restent dans un fichier `.env` local et ne sont jamais commites.

## Structure

```text
BRIEF.md                 Sujet et objectifs
ARCHITECTURE.md          Architecture cible et flux de demo
DATASETS.md              Donnees autorisees et regles de confidentialite
EVALUATION.md            Mesures et grille de notation
SUBMISSION.md            Checklist de rendu des equipes
EVALUATOR_GUIDE.md       Procedure de notation commune
contracts/               Contrats JSON de l'interface entre agents
data/sample-claim/       Dossier synthetique de demonstration
data/synthetic-dataset/  Cas, polices et contrat synthetiques
data/vehide/             Instructions pour le dataset image principal

backend/vericlaim/       Implementation de cette equipe (schemas, agents, orchestrateur, ...)
backend/tests/           Tests pytest (4 cas, perturbations, arbitre aveugle, schemas)
eval/                    Mini banc d'evaluation (make eval)
docs/                    decisions.md, limits.md, demo-script.md de cette equipe
results/                 example-decision.json, metrics.json, report.md, letters/
runs/                    Traces d'execution par dossier (ignore par git)
```

## Services optionnels

Une implementation locale est acceptable. Les services suivants sont facultatifs : un fournisseur LLM, Supabase pour la persistance et Langfuse pour la tracabilite. Les equipes doivent documenter leurs choix et les limites de leur prototype.

## Licence des donnees

Chaque equipe doit verifier la licence des jeux de donnees externes utilises et l'indiquer dans sa presentation. Le dossier `data/sample-claim` est synthetique et fourni uniquement pour la demonstration.