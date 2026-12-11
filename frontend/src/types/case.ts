// Mirrors the JSON shape eval/export_frontend_data.py writes to src/data/cases.json and
// src/data/metrics.json. Keep these two in sync by hand if that script's output changes --
// there is no shared schema generator between Python and TypeScript this session.

export type Decision = "covered" | "not_covered" | "undetermined";
export type Route = "automatic" | "human_review" | "fraud_review";
export type CitationKind = "evidence" | "clause";

export interface Citation {
  id: string;
  kind: CitationKind;
  text: string;
}

export interface TraceStep {
  name: string;
  status: "ok" | "error";
  latencyMs: number;
  detail: string | null;
}

export interface Evidence {
  id: string;
  sourceType: string;
  sourceRef: string | null;
  claim: string;
  confidence: number;
}

export interface Attachment {
  name: string;
  kind: string;
  url: string;
  text: string | null;
}

export interface ClaimInput {
  policyId: string | null;
  coverage: string[];
  deductibleEur: number | null;
  incidentDate: string;
  incidentType: string;
  description: string;
  declaredAmountEur: number | null;
  attachments: Attachment[];
}

export interface CaseData {
  claimId: string;
  input: ClaimInput | null;
  decision: Decision;
  route: Route;
  fraudScore: number;
  fraudRisk?: string;
  fraudSignals: string[];
  eligibleAmountEur: number | null;
  confidence: number;
  needsHumanReview: boolean;
  explanation: string;
  errorStates: string[];
  citations: Citation[];
  trace: TraceStep[];
  letter: string;
  evidences: Evidence[];
}

export interface PerturbationResult {
  name: string;
  claim_id: string;
  decision: string;
  route: string;
  error_states: string[];
  passed: boolean;
}

export interface CaseMetricRow {
  claim_id: string;
  decision: string;
  decision_expected: string;
  decision_ok: boolean;
  route: string;
  route_expected: string;
  route_ok: boolean;
  fraud_risk: string;
  fraud_risk_expected: string;
  fraud_risk_ok: boolean;
  citations_ok: boolean;
  invalid_citation: boolean;
  latency_ms: number;
}

export interface Metrics {
  cases: CaseMetricRow[];
  decision_accuracy: number;
  route_accuracy: number;
  fraud_confusion_accuracy: number;
  fraud_confusion_matrix: Record<string, Record<string, number>>;
  invalid_citation_rate: number;
  latency_mean_ms: number;
  perturbations: PerturbationResult[];
}
