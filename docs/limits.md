# Limites, cout, latence, risques

Etat honnete du prototype a la fin de cette session de 2h (voir `PLAN.md` pour le detail
des milestones et `docs/decisions.md` pour le raisonnement derriere chaque choix). Rien
ci-dessous n'est cache : chaque limite est un choix documente, pas un oubli.

## Ce qui n'est pas fait, et pourquoi

- **Couche LLM : jamais requise.** Images : les regles d'abord ; seules les images que les
  regles ne savent pas lire (vraies photos, dessin sans zone connue) passent au modele de
  vision local, s'il tourne (M22b). `make test` et `make eval` sont toujours lus par les regles. Sans opt-in
  `VERICLAIM_ARBITER/LETTER=llm`, le reste est exactement ce qu'il etait : 5 clauses, un
  domaine unique, les regles de fraude/coherence, tout couvert par du code deterministe
  (voir `docs/decisions.md`, M5/M6). Avec un modele local (Ollama, voir "Modeles locaux"), trois roles
  optionnels existent -- arbitre, vision, lettre -- chacun avec son propre filet de
  securite deterministe et sa propre regression de repli. `eval/model_bench.py`
  (`/pick-model`, `make model-bench`) et `config/models.yaml` sont construits.
- **API locale minimale, pas de base de donnees.** `make api` lance une API HTTP en
  bibliotheque standard (pas FastAPI : zero dependance a installer), sur 127.0.0.1
  uniquement, sans authentification : elle est faite pour une demonstration sur une seule
  machine, pas pour etre exposee sur un reseau. Les dossiers deposes sont de simples
  dossiers dans `data/inbox/` (pas de SQLite/Supabase), ignores par git. Les dossiers
  deposes depuis le site ne sont pas compares a un resultat attendu : ils n'entrent pas dans
  les metriques.
- **Portail.** Deux versions, deux usages : `make portal` genere `results/portal.html`
  (page statique auto-suffisante, zero dependance, pour ouvrir un seul fichier sans rien
  installer) et `frontend/` est le vrai Next.js + TypeScript + Tailwind de BRIEF.md (`make
  web` pour le dev, `make web-build` pour l'export statique -- voir `docs/decisions.md`,
  M13 et M14). Les deux lisent les memes donnees reelles (citations deja resolues vers leur
  texte, jamais juste un id) et n'appellent aucun LLM. Le Next.js est exporte en statique ; seules les pages
  « Deposer un dossier » et le suivi d'un dossier depose appellent l'API locale (`make api`),
  et disent clairement comment la lancer si elle ne tourne pas.
- **Pas d'agent audio.** Marque BONUS depuis le depart ; aucune donnee audio synthetique
  n'existe encore dans le depot.
- **Image : les regles d'abord, le modele de vision local ensuite (M22b).**
  `backend/vericlaim/agents/image.py` lit les dessins SVG par un lexique de zones/couleurs
  code en dur (les 3 SVG de demonstration : 3 sur 3). Seule une image que ce lexique ne sait
  pas lire (vraie photo .jpg/.png, ou SVG sans zone connue) passe au modele de vision local
  (`qwen2.5vl:3b`), actif par defaut si un serveur Ollama repond, valide contre le meme
  vocabulaire ferme ; sans serveur, ou si sa reponse est rejetee, c'est `extraction_failed`
  avec la raison dans la trace -- jamais un crash. BM25/dense retrieval
  pour les clauses, le reranker, et le telechargement VehiDE/CarDD ne sont pas faits --
  aucun gain de precision attendu sur un contrat a 5 clauses et 3 SVG (voir
  `docs/decisions.md`, M5).
- **Pas de held-out set separe.** Les 4 cas de `data/synthetic-dataset` sont a la fois les
  donnees de demo et les seules donnees de test cette session (dev set). Aucune regle, aucun
  seuil n'a ete ajuste contre un jeu different et non vu. `results/report.md` le dit en
  premiere ligne plutot que de presenter les 100% d'exactitude comme une generalisation.
- **Pas de precision/rappel/F1 pour la fraude.** A 4 cas labelises et 3 classes de risque, un
  ratio precision/rappel serait un ratio de petits entiers qui parait plus rigoureux qu'il ne
  l'est. La matrice de confusion dans `results/report.md` est la version honnete de la meme
  information a cette echelle.
- **Pas de presentation (slides) preparee.** `docs/demo-script.md` (ce milestone) donne le
  script de demonstration de 5-8 minutes ; aucun support visuel separe n'a ete prepare.

## Cout et latence

- **Cout** : nul -- aucune API cloud, aucune cle. Le mode par defaut est du Python local ;
  la couche LLM optionnelle tourne sur des modeles locaux (Ollama, loopback uniquement), donc
  0 EUR par dossier et aucune donnee ne quitte la machine. Le seul cout est le temps CPU/GPU
  et l'espace disque des modeles (4 modeles, ~11,4 Go : 1,0 a 4,7 Go chacun, voir
  `models/README.md`). Un cache disque par
  prompt evite de refaire l'inference sur les reruns d'evaluation.
- **Latence** : mesuree dans `results/metrics.json` (`latency_mean_ms`, de l'ordre du
  milliseconde par dossier) et par etape dans `runs/<claim_id>/trace.json`. C'est du Python
  en memoire, deterministe, sans appel reseau. Mesure sur ce poste (CPU seul) quand un
  modele local intervient : ~23 s par vraie photo lue par le modele de vision (jamais pour
  les dessins de demonstration, lus par les regles), ~15-45 s par appel pour l'arbitre ou
  la lettre si on les active ; un cache disque rend les reruns instantanes.

## Risques connus

- **Modeles locaux optionnels faibles sur les cas ambigus.** Benchmark local (M19b) : le
  meilleur arbitre sous licence permissive (`qwen2.5:7b`, Apache-2.0) obtient 3 cas sur 4
  et repond `not_covered` au lieu de `undetermined` pour CLM-SYN-003 (contradictions) ; ses
  citations sont valides, donc le validateur ne le rejette pas. Le VLM local peut aussi
  donner une zone valide mais fausse : il lit 2 dessins de demonstration sur 3 (vue
  arriere lue "pare-chocs avant"), et pour un dommage hors des 3 zones connues (un toit) il
  choisit quand meme l'une d'elles au lieu de "inconnue". Ces erreurs passent le
  vocabulaire ferme ; seule la confiance plus basse (0,7) les distingue. D'ou l'ordre
  retenu (M22b) : les regles lisent les dessins (3 sur 3), le modele ne sert que pour ce
  qu'elles ne savent pas lire. L'arbitre et la lettre restent opt-in.
- **Reproductibilite des modeles par machine.** Temperature 0 + graine fixe donnent les
  memes reponses sur un meme backend, pas d'un backend a l'autre (CPU vs Vulkan) : les
  scores du benchmark valent pour `make llm-serve` (CPU).
- **Lexique d'images fige.** Une nouvelle zone de dommage ou un nouveau SVG hors du lexique
  de `_ZONE_KEYWORDS` ne sera pas reconnu (erreur explicite, pas un faux resultat) tant que
  le lexique n'est pas etendu.
- **Jeu de clauses ferme.** `contract/retriever.py` suppose exactement 5 clauses connues ;
  un contrat reel en contiendrait beaucoup plus et justifierait BM25/dense retrieval, deja
  prevu en option (`rank_bm25`, `BAAI/bge-*`) mais non active.
- **Risque de fraude jamais presente comme preuve** (regle CLAUDE.md #5) : le score reste un
  ensemble de signaux explicables, jamais une accusation -- verifie en sortie reelle sur les
  4 cas et par les tests (`backend/tests/test_fraud.py`, `backend/tests/test_arbiter.py`).

## Prochaines etapes, par ordre de gain

1. Held-out set reel (generer des variantes des 4 cas avec `eval/perturb.py` comme point de
   depart, puis en creer des nouvelles jamais vues pendant le reglage des regles).
2. Persistance (SQLite) et authentification derriere l'API locale si le portail doit
   servir plusieurs utilisateurs ; aujourd'hui `data/inbox/` et 127.0.0.1 suffisent a la
   demonstration.
3. Couche LLM : etendre au mapping de clauses si le contrat grandit au-dela de 5 clauses
   (toujours inutile sur le jeu actuel, voir `docs/decisions.md` M5/M6) ; eventuellement un
   modele dedie par role plutot qu'un seul modele pour les trois (M17 a deja la structure
   -- `config/models.yaml` -- pour ca).
4. Image : lexique SVG etendu ; chemin raster deja construit (VLM, M17), YOLO-World
   resterait une option si le volume d'images raster justifie un modele dedie.
