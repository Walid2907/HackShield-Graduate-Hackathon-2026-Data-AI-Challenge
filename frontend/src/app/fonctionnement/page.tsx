import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Le parcours d'un dossier, VeriClaim" };

type Engine = "rules" | "rules+model" | "none";

interface Branch {
  title: string;
  text: string;
  file?: string;
  engine?: Engine;
}

interface Stage {
  title: string;
  text: string;
  file: string;
  engine: Engine;
  branches?: Branch[];
  exit?: string;
  boundary?: boolean;
}

const ENGINE_LABEL: Record<Engine, string> = {
  rules: "Règles fixes",
  "rules+model": "Règles fixes, modèle local en option",
  none: "Pas encore traité",
};

// The real order of backend/vericlaim/orchestrator.py. Every step is code; the optional
// local models only ever replace a step's author, never the checks around it.
const STAGES: Stage[] = [
  {
    title: "Le dossier arrive",
    text: "Trois portes d'entrée, une seule chaîne de traitement derrière. Chaque dossier devient un dossier sur le disque : la déclaration (claim.json) et ses pièces jointes.",
    file: "api.py, data/inbox/",
    engine: "rules",
    branches: [
      {
        title: "Par ce site",
        text: "La page « Déposer un dossier » envoie la déclaration et les fichiers au service d'analyse local, qui les range dans data/inbox.",
        file: "api.py",
      },
      {
        title: "Par un dossier posé à la main",
        text: "Un dossier copié dans data/inbox (claim.json et pièces) est pris en compte tel quel.",
        file: "data/inbox/",
      },
      {
        title: "Par le jeu de test",
        text: "Les 4 dossiers fictifs du sujet, dont le résultat attendu est connu.",
        file: "data/synthetic-dataset/",
      },
    ],
  },
  {
    title: "Contrôle d'entrée",
    text: "Le dossier est-il lisible et complet ? Champs obligatoires, contrat connu, pièces présentes, types de fichiers acceptés.",
    file: "ingest.py",
    engine: "rules",
    exit: "Dossier illisible : état « invalid_input », le dossier part chez un gestionnaire avec une lettre d'attente. La chaîne ne plante jamais.",
  },
  {
    title: "Chaque pièce est lue, toutes en même temps",
    text: "Des lecteurs spécialisés travaillent en parallèle. Chacun réduit sa pièce à des notes courtes, avec l'endroit exact où il les a lues et un degré de certitude.",
    file: "agents/",
    engine: "rules+model",
    branches: [
      { title: "Formulaire", text: "Date, type de sinistre, récit, montant demandé, garanties et franchise du contrat.", file: "form.py", engine: "rules" },
      { title: "Photos", text: "Les dessins sont lus par règles. Ce que les règles ne savent pas lire (vraies photos, dessin inconnu) passe au modèle de vision local ; sans lui, la photo est signalée comme non lue.", file: "image.py", engine: "rules+model" },
      { title: "Devis", text: "Montant, date, référence et zone réparée.", file: "document.py", engine: "rules" },
      { title: "Enregistrement vocal", text: "Reconnu et signalé comme non lu : jamais confondu avec une photo.", file: "audio.py", engine: "none" },
    ],
    exit: "Pièce illisible : état « extraction_failed », visible sur la décision. Les autres pièces continuent.",
  },
  {
    title: "Le carnet de notes",
    text: "Toutes les notes sont réunies dans un seul carnet (l'EvidenceStore), au format imposé par le sujet. C'est la frontière du système : tout ce qui suit ne voit que ce carnet, jamais les fichiers.",
    file: "schemas.py",
    engine: "rules",
    boundary: true,
  },
  {
    title: "Deux contrôles, en parallèle",
    text: "Le carnet est relu sous deux angles, en même temps.",
    file: "fraud.py, consistency.py",
    engine: "rules",
    branches: [
      {
        title: "Signaux de risque",
        text: "Quatre signaux à poids fixe : devis daté avant l'accident, montant demandé éloigné du devis, contrat tout juste souscrit, récit vague. Une pièce manquante n'en est jamais un.",
        file: "fraud.py",
      },
      {
        title: "Cohérence entre les pièces",
        text: "Le type de sinistre est-il couvert ? Les dates et les montants concordent-ils d'une pièce à l'autre ?",
        file: "consistency.py",
      },
    ],
  },
  {
    title: "Les articles du contrat",
    text: "Selon les faits relevés, le système choisit parmi les cinq articles du contrat ceux qui s'appliquent (collision, exclusion des pannes, pièces à fournir, examen des incohérences, franchise) et les ajoute au carnet.",
    file: "contract/",
    engine: "rules",
  },
  {
    title: "La décision, prise à l'aveugle",
    text: "Le décideur lit uniquement le carnet. Il propose : pris en charge, non couvert ou en attente, le montant (devis moins franchise), l'orientation, et une explication dont chaque phrase cite une note ou un article.",
    file: "arbiter.py",
    engine: "rules+model",
    exit: "Erreur pendant la décision : le dossier part chez un gestionnaire, jamais de décision inventée.",
  },
  {
    title: "Vérification des références",
    text: "Chaque référence citée doit exister dans le carnet. Une référence inconnue fait rejeter la décision. Si elle vient du modèle local, il recommence, deux fois au plus.",
    file: "contract/citations.py",
    engine: "rules",
    exit: "Toujours une référence inconnue : état « citation_invalid », le rejet reste visible et le dossier part chez un gestionnaire.",
  },
  {
    title: "L'orientation",
    text: "Le dossier suit l'un de trois chemins.",
    file: "arbiter.py",
    engine: "rules",
    branches: [
      { title: "Traitement automatique", text: "Cas clair : pris en charge ou exclu par un article précis." },
      { title: "Gestionnaire", text: "Pièce manquante, pièce illisible ou référence rejetée : un humain décide." },
      { title: "Expert", text: "Signaux de risque élevés : un expert vérifie. Le système ne conclut jamais à une fraude." },
    ],
  },
  {
    title: "La lettre à l'assuré",
    text: "Un brouillon en français, à partir de la décision seule. Le modèle local peut le rédiger ; sa lettre est vérifiée par des règles (décision, montant, articles cités, aucune accusation) et remplacée par le modèle de lettre fixe si elle échoue.",
    file: "letter.py",
    engine: "rules+model",
  },
  {
    title: "Ce qui sort",
    text: "Tout est gardé et consultable.",
    file: "runs/, results/",
    engine: "rules",
    branches: [
      { title: "La décision", text: "Au format JSON, avec ses références et ses états d'erreur." },
      { title: "Le journal", text: "Chaque étape, son résultat et sa durée (runs/<dossier>/trace.json)." },
      { title: "La lettre", text: "Le brouillon, à relire par un gestionnaire avant envoi." },
      { title: "Ce site", text: "Le dossier tel que vous le voyez, et la page « Peut-on s'y fier ? » pour les 4 dossiers de test." },
    ],
  },
];

function EngineTag({ engine }: { engine: Engine }) {
  const tone =
    engine === "none"
      ? "border-wait text-wait"
      : engine === "rules+model"
        ? "border-ink bg-form text-ink"
        : "border-rule text-ink-soft";
  return (
    <span className={`inline-block rounded-full border px-2.5 py-0.5 text-sm ${tone}`}>
      {ENGINE_LABEL[engine]}
    </span>
  );
}

export default function PipelinePage() {
  return (
    <div className="flex flex-col gap-12">
      <header className="max-w-3xl">
        <h1 className="text-4xl font-bold leading-tight sm:text-5xl">
          Le parcours d&apos;un dossier, de son arrivée à la lettre
        </h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Voici, dans l&apos;ordre, tout ce qui arrive à un dossier. Chaque étape est du code
          aux règles fixes ; un modèle d&apos;IA installé sur l&apos;ordinateur ne lit que les
          photos que les règles ne savent pas lire, et deux autres étapes peuvent lui être
          confiées, toujours sous les mêmes contrôles. Le nom de
          fichier en petit renvoie au code, pour qui veut vérifier.
        </p>
      </header>

      <ol className="relative flex flex-col gap-6 before:absolute before:bottom-6 before:left-[1.35rem] before:top-6 before:w-1 before:rounded before:bg-rule">
        {STAGES.map((stage, i) => (
          <li key={stage.title} className="relative grid grid-cols-[2.75rem_1fr] gap-x-4">
            <span
              aria-hidden="true"
              className={`relative z-10 flex h-11 w-11 items-center justify-center rounded-full text-lg font-bold ${
                stage.boundary ? "bg-marker text-ink ring-4 ring-paper" : "bg-ink text-white ring-4 ring-paper"
              }`}
            >
              {i + 1}
            </span>
            <div
              className={`rounded-lg border bg-white p-5 sm:p-6 ${
                stage.boundary ? "border-2 border-ink" : "border-rule"
              }`}
            >
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
                <h2 className="text-2xl font-bold leading-tight">
                  <span className="sr-only">Étape {i + 1} : </span>
                  {stage.title}
                </h2>
                <EngineTag engine={stage.engine} />
              </div>
              <p className="mt-2 max-w-[70ch]">{stage.text}</p>
              <p className="mt-1 text-sm text-ink-soft">
                Code : <code>{stage.file}</code>
              </p>

              {stage.branches && (
                <ul
                  className={`mt-5 grid gap-3 ${
                    stage.branches.length >= 4
                      ? "sm:grid-cols-2 xl:grid-cols-4"
                      : stage.branches.length === 3
                        ? "md:grid-cols-3"
                        : "md:grid-cols-2"
                  }`}
                >
                  {stage.branches.map((b) => (
                    <li key={b.title} className="flex flex-col gap-1 rounded-md bg-paper p-4">
                      <span className="font-bold">{b.title}</span>
                      <span className="text-ink-soft">{b.text}</span>
                      {(b.file || (b.engine && b.engine !== stage.engine)) && (
                        <span className="mt-auto flex flex-wrap items-center gap-2 pt-2 text-sm text-ink-soft">
                          {b.file && <code>{b.file}</code>}
                          {b.engine && b.engine !== "rules" && <EngineTag engine={b.engine} />}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}

              {stage.exit && (
                <p className="mt-5 border-l-4 border-wait pl-4">
                  <span className="font-bold text-wait">Si ça coince. </span>
                  {stage.exit}
                </p>
              )}
            </div>
          </li>
        ))}
      </ol>

      <section aria-labelledby="modeles" className="max-w-3xl">
        <h2 id="modeles" className="text-2xl font-bold">
          Et l&apos;intelligence artificielle ?
        </h2>
        <p className="mt-3">
          Les règles d&apos;abord, le modèle ensuite. Les dessins des dossiers de test sont lus
          par des règles fixes, exactes et instantanées. Seules les photos que les règles ne
          savent pas lire passent à un modèle d&apos;IA installé sur l&apos;ordinateur, sans
          internet ; sa réponse doit nommer une zone connue, sinon elle est écartée. La décision
          et la lettre restent écrites par des règles fixes : un modèle peut les rédiger si on
          l&apos;active, mais sur nos dossiers de test les règles font mieux. Tout ce que
          produit un modèle passe les mêmes contrôles. Le détail est dans{" "}
          <Link href="/confiance" className="font-bold underline underline-offset-4">
            Peut-on s&apos;y fier ?
          </Link>
        </p>
        <p className="mt-6">
          <Link href="/claims/CLM-SYN-003" className="font-bold underline underline-offset-4">
            Voir ces étapes sur un vrai dossier
          </Link>
          {" "}ou{" "}
          <Link href="/deposer" className="font-bold underline underline-offset-4">
            déposer le vôtre
          </Link>
          .
        </p>
      </section>
    </div>
  );
}
