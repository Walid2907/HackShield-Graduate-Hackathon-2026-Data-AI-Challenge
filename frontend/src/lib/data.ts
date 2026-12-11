import fs from "node:fs";
import path from "node:path";
import casesJson from "@/data/cases.json";
import metricsJson from "@/data/metrics.json";
import type { CaseData, CaseMetricRow, Metrics } from "@/types/case";

// Server-side only (pages rendered at build time). Client pages talk to the API instead.
const cases = casesJson as CaseData[];
const metrics = metricsJson as Metrics;

// Claims from data/inbox/, exported by eval/export_frontend_data.py into a git-ignored
// file: they may not be synthetic, so they never sit in the committed cases.json.
function readInboxCases(): CaseData[] {
  const file = path.join(process.cwd(), "src", "data", "inbox-cases.json");
  if (!fs.existsSync(file)) return [];
  try {
    return JSON.parse(fs.readFileSync(file, "utf-8")) as CaseData[];
  } catch {
    return [];
  }
}

const inboxCases = readInboxCases();

export function getCases(): CaseData[] {
  return cases;
}

export function getInboxCases(): CaseData[] {
  return inboxCases;
}

export function getAllCases(): CaseData[] {
  return [...cases, ...inboxCases];
}

export function getCase(claimId: string): CaseData | undefined {
  return getAllCases().find((c) => c.claimId === claimId);
}

export function getMetrics(): Metrics {
  return metrics;
}

export function getCaseMetric(claimId: string): CaseMetricRow | undefined {
  return metrics.cases.find((c) => c.claim_id === claimId);
}
