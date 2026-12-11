// Plain-English wording for everything the pipeline outputs, so a reader without any
// technical background never meets an internal code (covered, fraud_review, C-04...).
// Fraud wording follows rule 5: risk signals and "needs checking", never "fraud detected".
import type { CaseData, Decision, Route } from "@/types/case";

export type Tone = "ok" | "no" | "wait";

export interface Verdict {
  stamp: string;
  tone: Tone;
  route: string;
}

export const ROUTE_TEXT: Record<Route, string> = {
  automatic: "Handled automatically, no human needed",
  human_review: "Sent to a claims handler to decide",
  fraud_review: "Sent to an expert to check",
};

export function verdictOf(decision: Decision, route: Route): Verdict {
  if (decision === "covered") return { stamp: "Covered", tone: "ok", route: ROUTE_TEXT[route] };
  if (decision === "not_covered") return { stamp: "Not covered", tone: "no", route: ROUTE_TEXT[route] };
  return {
    stamp: route === "fraud_review" ? "Expert check" : "Incomplete",
    tone: "wait",
    route: ROUTE_TEXT[route],
  };
}

export const RISK_LABEL: Record<string, string> = {
  low: "Low",
  unknown: "Cannot assess",
  high: "High, needs checking",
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
    title: "A scrape while parking",
    notice:
      "The simple case. The system finds the amount on the quote, subtracts the deductible and cites the two policy clauses that justify it.",
    demo: true,
  },
  "CLM-SYN-002": {
    title: "Front impact, but no quote",
    notice:
      "A document is missing. The system does not guess: it hands the claim to a claims handler, and notes that a missing document is not a sign of fraud.",
    demo: true,
  },
  "CLM-SYN-003": {
    title: "Major damage, dates that don't add up",
    notice:
      "The quote is dated before the accident and the claimed amount is five times higher. The system flags these inconsistencies for an expert, without accusing anyone.",
    demo: true,
  },
  "CLM-SYN-004": {
    title: "Engine failure, no accident",
    notice:
      "The policy does not cover mechanical failures. The system declines automatically and cites the clause that excludes them.",
    demo: true,
  },
};

export function storyOf(c: CaseData): Story {
  const story = STORIES[c.claimId];
  if (story) return story;
  return {
    title: c.input?.description || "Car insurance claim",
    notice: c.explanation,
    demo: false,
  };
}

export function caseNumber(claimId: string): string {
  const n = Number(claimId.split("-").pop());
  return Number.isFinite(n) ? String(n) : claimId;
}

export const CLAUSE_TITLE: Record<string, string> = {
  "C-01": "Collision damage",
  "C-02": "Mechanical failure exclusion",
  "C-03": "Required documents",
  "C-04": "Review when documents conflict",
  "C-05": "Deductible",
};

export const INCIDENT_TYPE: Record<string, string> = {
  collision: "Collision",
  mechanical_failure: "Mechanical failure",
  theft: "Theft",
  glass: "Glass breakage",
};

export const COVERAGE: Record<string, string> = {
  collision_damage: "collision damage",
  theft: "theft",
  glass: "glass breakage",
  third_party_liability: "third-party liability only",
};

export const SOURCE_LABEL: Record<string, string> = {
  form: "Form",
  image: "Photo",
  pdf: "Quote",
  contract: "Policy",
  audio: "Recording",
};

export const ATTACHMENT_LABEL: Record<string, string> = {
  image: "Damage photo",
  pdf: "Garage quote",
  audio: "Voice recording",
};

export const ERROR_LABEL: Record<string, string> = {
  invalid_input: "Unreadable or incomplete claim",
  low_quality: "Document quality too low",
  extraction_failed: "A document could not be read",
  citation_invalid: "Reasoning rejected: unknown reference",
  needs_human_review: "Human review needed",
};

export function stepLabel(name: string): string {
  const [kind, file] = name.split(":");
  const fixed: Record<string, string> = {
    validate: "Check that the claim is complete and readable",
    form: "Read the claim form",
    fraud: "Look for risk signals",
    consistency: "Compare the documents with each other",
    clause_lookup: "Find the policy clauses that apply",
    arbiter: "Decide, without access to the original files",
    letter: "Draft the letter",
  };
  if (kind === "image") return `Analyse the photo ${file}`;
  if (kind === "pdf") return `Read the document ${file}`;
  if (kind === "audio") return `Listen to the recording ${file}`;
  return fixed[name] ?? name;
}

const euro = new Intl.NumberFormat("en-GB", {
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
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export function evidenceAnchor(citationId: string): string {
  return citationId.startsWith("ev-") ? citationId : `ev-clause-${citationId.toLowerCase()}`;
}
