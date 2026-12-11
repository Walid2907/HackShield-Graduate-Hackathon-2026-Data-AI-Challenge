// Plain-French wording for everything the pipeline outputs, so a reader without any
// technical background never meets an internal code (covered, fraud_review, C-04...).
// Fraud wording follows rule 5: risk signals and "requires review", never "fraud detected".
import type { CaseData, Decision, Route } from "@/types/case";

export type Tone = "ok" | "no" | "wait";

export interface Verdict {
  stamp: string;
  tone: Tone;
  route: string;
}

export function verdictOf(decision: Decision, route: Route): Verdict {
  const routeText: Record<Route, string> = {
    automatic: "Traité automatiquement, sans intervention humaine",
    human_review: "Transmis à un gestionnaire pour décision",
    fraud_review: "Transmis à un expert pour vérification",
  };
  if (decision === "covered") return { stamp: "Pris en charge", tone: "ok", route: routeText[route] };
  if (decision === "not_covered") return { stamp: "Non couvert", tone: "no", route: routeText[route] };
  return {
    stamp: route === "fraud_review" ? "À vérifier par un expert" : "À compléter",
    tone: "wait",
    route: routeText[route],
  };
}

export const RISK_LABEL: Record<string, string> = {
  low: "Faible",
  unknown: "Non évaluable",
  high: "Élevé, à vérifier",
};

export interface Story {
  title: string;
  notice: string;
  // True for the four demonstration files, whose notice is hand-written guidance; false
  // for any other claim, whose notice is the decision's own explanation.
  demo: boolean;
}

// The four demonstration files. Written for a first-time reader: what happened, and the
// one thing worth noticing in how the system handled it.
const STORIES: Record<string, Story> = {
  "CLM-SYN-001": {
    title: "Accrochage en se garant",
    notice:
      "Le cas simple. Le système retrouve le montant du devis, retire la franchise et cite les deux articles du contrat qui le justifient.",
    demo: true,
  },
  "CLM-SYN-002": {
    title: "Choc à l'avant, mais pas de devis",
    notice:
      "Une pièce manque. Le système ne devine pas : il transmet à un gestionnaire, et rappelle qu'une pièce manquante n'est pas un signe de fraude.",
    demo: true,
  },
  "CLM-SYN-003": {
    title: "Gros dégâts, dates qui ne collent pas",
    notice:
      "Le devis est daté avant l'accident et le montant déclaré est cinq fois plus élevé. Le système relève ces incohérences pour un expert, sans accuser personne.",
    demo: true,
  },
  "CLM-SYN-004": {
    title: "Panne moteur, sans accident",
    notice:
      "Le contrat ne couvre pas les pannes mécaniques. Le système refuse automatiquement et cite l'article qui l'exclut.",
    demo: true,
  },
};

export function storyOf(c: CaseData): Story {
  const story = STORIES[c.claimId];
  if (story) return story;
  return {
    title: c.input?.description || "Dossier de sinistre",
    notice: c.explanation,
    demo: false,
  };
}

export function caseNumber(claimId: string): string {
  const n = Number(claimId.split("-").pop());
  return Number.isFinite(n) ? String(n) : claimId;
}

export const CLAUSE_TITLE: Record<string, string> = {
  "C-01": "Dommages causés par une collision",
  "C-02": "Exclusion des pannes mécaniques",
  "C-03": "Pièces justificatives à fournir",
  "C-04": "Examen en cas d'incohérences",
  "C-05": "Franchise",
};

export const INCIDENT_TYPE: Record<string, string> = {
  collision: "Collision",
  mechanical_failure: "Panne mécanique",
  theft: "Vol",
  glass: "Bris de glace",
};

export const COVERAGE: Record<string, string> = {
  collision_damage: "dommages de collision",
  theft: "vol",
  glass: "bris de glace",
  third_party_liability: "responsabilité civile seule",
};

export const SOURCE_LABEL: Record<string, string> = {
  form: "Formulaire",
  image: "Photo",
  pdf: "Devis",
  contract: "Contrat",
  audio: "Enregistrement",
};

export const ATTACHMENT_LABEL: Record<string, string> = {
  image: "Photo des dégâts",
  pdf: "Devis du garage",
  audio: "Enregistrement vocal",
};

export const ERROR_LABEL: Record<string, string> = {
  invalid_input: "Dossier illisible ou incomplet",
  low_quality: "Pièce de qualité insuffisante",
  extraction_failed: "Une pièce n'a pas pu être lue",
  citation_invalid: "Justification rejetée : référence inconnue",
  needs_human_review: "Revue humaine nécessaire",
};

export function stepLabel(name: string): string {
  const [kind, file] = name.split(":");
  const fixed: Record<string, string> = {
    validate: "Vérification que le dossier est complet et lisible",
    form: "Lecture du formulaire de déclaration",
    fraud: "Recherche de signaux de risque",
    consistency: "Comparaison des pièces entre elles",
    clause_lookup: "Recherche des articles du contrat applicables",
    arbiter: "Décision, prise sans accès aux fichiers d'origine",
    letter: "Rédaction de la lettre",
  };
  if (kind === "image") return `Analyse de la photo ${file}`;
  if (kind === "pdf") return `Lecture du document ${file}`;
  if (kind === "audio") return `Écoute de l'enregistrement ${file}`;
  return fixed[name] ?? name;
}

const euro = new Intl.NumberFormat("fr-FR", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
});

export function formatEuro(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : euro.format(value);
}

export function formatDate(iso: string): string {
  const d = new Date(`${iso}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
}

export function evidenceAnchor(citationId: string): string {
  return citationId.startsWith("ev-") ? citationId : `ev-clause-${citationId.toLowerCase()}`;
}
