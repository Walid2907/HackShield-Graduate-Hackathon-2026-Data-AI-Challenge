import casesJson from "@/data/cases.json";
import metricsJson from "@/data/metrics.json";
import type { CaseData, Metrics } from "@/types/case";

const cases = casesJson as CaseData[];
const metrics = metricsJson as Metrics;

export function getCases(): CaseData[] {
  return cases;
}

export function getCase(claimId: string): CaseData | undefined {
  return cases.find((c) => c.claimId === claimId);
}

export function getMetrics(): Metrics {
  return metrics;
}
