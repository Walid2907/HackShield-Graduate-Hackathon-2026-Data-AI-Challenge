// Browser-side calls to the local API (backend/vericlaim/api.py, `make api`).
import { API_BASE } from "@/lib/files";
import type { CaseData } from "@/types/case";

export interface PolicyOption {
  policyId: string;
  product: string | null;
  coverage: string[];
  deductibleEur: number;
}

export interface Submission {
  incidentDate: string;
  incidentType: string;
  description: string;
  declaredAmountEur: number | null;
  policyId: string;
  attachments: { name: string; contentBase64: string }[];
}

// Thrown when the API cannot be reached at all (not started), as opposed to a refusal.
export class ApiOffline extends Error {}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new ApiOffline("The analysis service is not answering.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error ?? `Error ${response.status}`);
  }
  return body as T;
}

export const fetchPolicies = () => call<PolicyOption[]>("/api/policies");
export const fetchClaims = () => call<CaseData[]>("/api/claims");
export const fetchClaim = (id: string) => call<CaseData>(`/api/claims/${encodeURIComponent(id)}`);
export const submitClaim = (s: Submission) =>
  call<CaseData>("/api/claims", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(s),
  });

export async function toBase64(file: Blob): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}
