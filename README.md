# VeriClaim Hackathon

VeriClaim est un prototype de tri et d'arbitrage de sinistres d'assurance. Le systeme recoit un dossier de sinistre automobile et produit une decision traceable, un score de risque de fraude et un projet de lettre.

Ce depot est le kit de depart des equipes. Il contient le sujet, le perimetre recommande, les contrats d'echange, un dossier de demonstration et la grille d'evaluation.

## Notre prototype : installer et lancer (niveau Advanced)

Implementation de cette equipe : `backend/vericlaim/` (package Python), niveau **Advanced**
du brief. Deterministe par defaut -- `make install`/`make test`/`make eval`/`make run`
n'exigent ni modele ni cle API. Une couche LLM optionnelle, **uniquement avec des modeles
locaux** (Ollama sur cette machine, aucune API cloud, aucune cle), existe pour trois roles
(arbitre/vision/lettre). Pour les images : les regles d'abord, puis le modele de vision
local (s'il tourne, `make llm-serve`) pour ce que les regles ne savent pas lire (vraies
photos, dessin sans zone connue) ; `VERICLAIM_VISION=rules` le coupe. Arbitre et lettre restent a activer avec
`VERICLAIM_<ROLE>=llm`. `make test` et `make eval` lisent les images par les regles, pour
des resultats identiques sur toute machine -- voir `docs/decisions.md` (M17, M19, M22).

```bash
make install   # pip install -e .[dev] ; verifie que pydantic/jsonschema/pytest s'importent
make test      # pytest -- 181 tests, 100% deterministes, jamais besoin de modele
make lint      # ruff check backend eval
make run CLAIM=CLM-SYN-001   # execute un dossier complet, affiche la Decision en JSON
make eval      # ecrit results/metrics.json + results/report.md
make portal    # ecrit results/portal.html -- portail de revue + tableau de bord (statique)
make report    # ecrit docs/VeriClaim_Rapport.pdf (besoin de `pip install reportlab`)

# Couche LLM optionnelle, modeles locaux (Ollama) :
make llm-serve                        # serveur Ollama local (127.0.0.1:11434, CPU), a laisser tourner
make llm-pull                         # telecharge les modeles de config/models.yaml + leurs licences
                                      # (modeles, licences et emplacement : models/README.md)
make install-llm                      # installe pyyaml (jamais requis par make install)
VERICLAIM_ARBITER=llm VERICLAIM_LETTER=llm make run CLAIM=CLM-SYN-001
make model-bench   # /pick-model : benchmarke les modeles locaux installes
make test-llm      # pytest -m llm -- appels reels au modele local, jamais dans make test
```

`CLAIM` accepte `sample` (le dossier `data/sample-claim/`), l'un des 4 cas synthetiques
(`CLM-SYN-001` a `CLM-SYN-004`, voir la table dans `CLAUDE.md`) ou l'identifiant d'un
dossier depose dans `data/inbox/` (voir plus bas). Chaque run ecrit sa decision
a l'ecran, sa lettre dans `results/letters/<claim_id>.txt` et sa trace dans
`runs/<claim_id>/trace.json`.

Pour le script de demonstration minute par minute : [docs/demo-script.md](docs/demo-script.md).
Pour la video de demonstration (~97s, francais, sous-titree) : [demo/vericlaim-demo.mp4](demo/vericlaim-demo.mp4) -- la regenerer : [demo/video/README.md](demo/video/README.md).
Pour les limites, le cout et la latence : [docs/limits.md](docs/limits.md).
Pour le detail de chaque choix technique : [docs/decisions.md](docs/decisions.md).
Pour la presentation courte (approche/architecture/resultats) demandee par le sujet :
[docs/VeriClaim_Rapport.pdf](docs/VeriClaim_Rapport.pdf).

Le portail (Next.js + TypeScript + Tailwind, voir [frontend/README.md](frontend/README.md))
montre les 4 dossiers de demonstration, le parcours complet d'un dossier, et permet de
**deposer un nouveau dossier** ; pour ce dernier, l'API locale doit tourner :

```bash
cd frontend && npm install   # une fois
make api         # API locale, http://127.0.0.1:8000 (depot d'un dossier, lecture des resultats)
make web         # npm run dev -- http://localhost:3000 (depuis la racine du depot)
make web-build   # npm run build -- export statique dans frontend/out/
```

Un nouveau dossier peut aussi etre ajoute a la main : un dossier `data/inbox/<ID>/` contenant
`claim.json` (meme forme que `data/sample-claim/claim.json`, ou `policy_id` vers
`data/synthetic-dataset/policies.json`) et ses pieces, puis `make run CLAIM=<ID>`. Le site
l'affiche au prochain `make web`/`make web-build`. `data/inbox/` est ignore par git.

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

backend/vericlaim/       Implementation de cette equipe (schemas, agents, orchestrateur,
                         llm_client.py, arbiter_llm.py -- couche LLM optionnelle, M17)
backend/tests/           Tests pytest (4 cas, perturbations, arbitre aveugle, schemas, ...)
config/                  models.yaml -- choix de modele par role LLM (/pick-model)
eval/                    Mini banc d'evaluation (make eval), portail statique (make portal),
                         export des donnees pour le frontend, model_bench.py (/pick-model)
frontend/                Next.js + TypeScript + Tailwind -- portail pour le jury, sans jargon :
                         les 4 dossiers, leurs preuves, la lettre, et /confiance (resultats,
                         pieges, garanties, limites). make web / make web-build
demo/                    record.py (Playwright), generate_narration.py (edge-tts),
                         video/ (Remotion), vericlaim-demo.mp4 -- voir docs/decisions.md M18
docs/                    decisions.md, limits.md, demo-script.md, VeriClaim_Rapport.pdf
results/                 example-decision.json, metrics.json, report.md, portal.html,
                         letters/, model-benchmark.json/.md
runs/                    Traces d'execution par dossier, cache LLM (ignore par git)
```

## Services optionnels

Une implementation locale est acceptable. Les services suivants sont facultatifs : un fournisseur LLM, Supabase pour la persistance et Langfuse pour la tracabilite. Les equipes doivent documenter leurs choix et les limites de leur prototype.

## Licence des donnees

Chaque equipe doit verifier la licence des jeux de donnees externes utilises et l'indiquer dans sa presentation. Le dossier `data/sample-claim` est synthetique et fourni uniquement pour la demonstration.