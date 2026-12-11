import type { Route } from "@/types/case";

const ROUTE_STYLES: Record<Route, string> = {
  automatic: "bg-emerald-100 text-emerald-800",
  human_review: "bg-amber-100 text-amber-800",
  fraud_review: "bg-rose-100 text-rose-800",
};

const ROUTE_LABELS: Record<Route, string> = {
  automatic: "automatique",
  human_review: "revue humaine",
  fraud_review: "revue fraude",
};

export function RouteBadge({ route }: { route: Route }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${ROUTE_STYLES[route]}`}
    >
      {ROUTE_LABELS[route]}
    </span>
  );
}

export function ErrorBadge({ errorStates }: { errorStates: string[] }) {
  if (errorStates.length === 0) return null;
  return (
    <span className="inline-flex items-center rounded-full bg-orange-100 px-2.5 py-0.5 text-xs font-semibold text-orange-800">
      erreur agent : {errorStates.join(", ")}
    </span>
  );
}

export function PassBadge({ passed }: { passed: boolean }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
        passed ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
      }`}
    >
      {passed ? "PASS" : "FAIL"}
    </span>
  );
}
