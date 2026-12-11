# Script de demonstration (< 5 minutes)

Suit le format de `SUBMISSION.md` : dossier entrant -> sorties des specialistes ->
EvidenceStore + preuves -> decision/citations/fraude -> cas degrade. Toutes les commandes
se lancent depuis la racine du depot, apres `make install`.

Une video de ~94s suit ce meme script (titre -> architecture -> les 3 cas -> tableau de
bord) : [demo/vericlaim-demo.mp4](../demo/vericlaim-demo.mp4), regeneree par
`python3 demo/record.py && python3 demo/generate_narration.py && cd demo/video && npx
remotion render DemoVideo ../vericlaim-demo.mp4` (voir `docs/decisions.md`, M18). Utile en
complement de ce script pour une presentation asynchrone ; le script ci-dessous reste la
reference pour la soutenance en direct.

## 0. Avant de commencer (hors chrono)

```bash
make install
make test
```

Dit a l'oral : "Tout tourne en local, sans cle API -- aucun appel LLM dans ce mode."

## 1. Cas normal -- CLM-SYN-001 (collision couverte) — ~1 min

```bash
make run CLAIM=CLM-SYN-001
```

A montrer dans la sortie JSON :
- `"decision": "covered"`, `"route": "automatic"`.
- `"citations"` : clauses `C-01`/`C-05` + les `evidence_id` precis (`ev-form-incident-date`,
  `ev-pdf-estimate-amount`, `ev-image-left-side-damage`) -- chaque citation pointe vers une
  preuve reelle dans l'EvidenceStore, jamais un texte libre.
- `"eligible_amount_eur": 1550.0` -- devis 1850 EUR moins franchise 300 EUR (clause C-05).
- La lettre generee : `results/letters/CLM-SYN-001.txt`.

A dire : "La clause C-05 et le montant viennent tous les deux d'une piece citee par son id,
pas d'un calcul invisible."

## 2. Cas suspect -- CLM-SYN-003 (revue fraude) — ~1.5 min

```bash
make run CLAIM=CLM-SYN-003
```

A montrer :
- `"route": "fraud_review"`, `"fraud_score": 1.0`, `"fraud_signals"` : 3 signaux nommes
  (devis date avant le sinistre, montant incoherent, vocabulaire vague).
- `"citations"` inclut `C-04` (contradiction) en plus de `C-01`.
- `"explanation"` dit explicitement "ne constituent pas une preuve de fraude" -- jamais
  "fraude detectee" (CLAUDE.md regle 5).
- `runs/CLM-SYN-003/trace.json` : chaque etape (form, document, image, fraud, consistency,
  clause_lookup, arbiter, letter) avec son statut et sa latence.

A dire : "Le score est un ensemble de signaux explicables ; la decision finale reste
`undetermined`, transmise a un gestionnaire humain -- jamais une accusation automatique."

## 3. Cas degrade -- CLM-SYN-002 (piece manquante) — ~1 min

```bash
make run CLAIM=CLM-SYN-002
```

A montrer :
- `"decision": "undetermined"`, `"route": "human_review"`, `"citations": ["C-03", ...]`.
- `"fraud_score": 0.0`, `"fraud_signals": []` -- **l'absence de piece n'est pas un signal de
  fraude** (clause C-03, CLAUDE.md regle 5), meme si le dossier part en revue humaine.

A dire : "Une piece manquante n'est jamais traitee comme un indice de fraude -- c'est juste
un dossier incomplet, route vers un humain."

## 4. Garanties de fond (si le temps le permet, ~0.5 min) — citation inventee + arbitre aveugle

```bash
pytest backend/tests/test_arbiter.py::test_arbiter_rejects_a_citation_that_was_never_embedded_in_the_store -q
pytest backend/tests/test_orchestrator.py::test_perturbation_invented_citation_is_rejected_end_to_end -q
pytest backend/tests/test_arbiter.py::test_arbiter_module_imports_no_file_or_io_module -q
```

A dire : "Une citation inventee est rejetee explicitement, pas corrigee en silence, et
l'arbitre lui-meme n'importe aucun module de fichier/IO -- il ne peut pas lire une piece
brute meme s'il le voulait."

## 5. Le portail du jury (alternative visuelle aux etapes 1-3) — ~2 min

```bash
make api    # terminal 1 : API locale (depot d'un dossier)
make web    # terminal 2 : http://localhost:3000
```

A montrer :
- Page d'accueil : les 4 dossiers avec leur tampon (« Pris en charge », « À vérifier par un
  expert », « À compléter », « Non couvert »).
- Dossier 3 : les pieces envoyees, les notes retenues, puis « Voir la preuve » sur une
  raison -- la note citee est surlignee en jaune.
- « Comment ça marche » : le parcours complet en 11 etapes, avec la sortie de secours de
  chaque etape.
- « Déposer un dossier » -> « Remplir avec un exemple » -> « Analyser le dossier » : la
  decision arrive avec la meme chaine que les 4 dossiers.
- « Peut-on s'y fier ? » : attendu vs obtenu, les 3 pieges, les limites.

A dire : "Tout ce qu'on voit vient de la vraie chaine ; aucun texte d'ecran n'est ecrit a
la main pour un dossier, sauf la phrase « Ce qu'il faut remarquer »."

## 6. Evaluation (si demande) — ~0.5 min

```bash
make eval
cat results/report.md
```

A dire en une phrase : "Ces 4 cas sont a la fois nos donnees de demo et nos seules donnees
de test -- pas de held-out set separe cette session, dit explicitement en premiere ligne du
rapport plutot que presente comme une generalisation."

## Questions anticipees -> ou regarder

| Question | Reponse courte | Fichier a l'appui |
| --- | --- | --- |
| Deterministe vs probabiliste ? | Deterministe partout ou une regle suffit ; le modele de vision local ne lit que les images que les regles ne savent pas lire ; arbitre et lettre par modele seulement sur demande. | `docs/decisions.md` (M19, M22b), `docs/limits.md` |
| Nouveau dossier ? | Par le site (« Déposer un dossier », `make api`) ou un dossier dans `data/inbox/` ; meme chaine, jamais dans les metriques. | `backend/vericlaim/api.py`, `docs/decisions.md` (M21) |
| Comment l'arbitre reste aveugle ? | Un seul argument (`EvidenceStore`), aucun import fichier/IO, teste par AST. | `backend/vericlaim/arbiter.py`, `test_arbiter_module_imports_no_file_or_io_module` |
| Citation inventee ? | Rejetee -> `citation_invalid` -> `human_review`, jamais corrigee en silence. | `backend/vericlaim/contract/citations.py`, perturbation `invented_citation` |
| Cas obligatoirement humains ? | Piece manquante (C-03), contradiction/fraude elevee, confiance basse, consistance ambigue. | `backend/vericlaim/arbiter.py` |
| Mesure / non mesure ? | Les 4 cas + 3 perturbations ; pas de held-out set, pas de precision/rappel/F1 a n=4. | `results/report.md`, `docs/limits.md` |
