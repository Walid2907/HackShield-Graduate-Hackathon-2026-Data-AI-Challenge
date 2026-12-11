import Link from "next/link";
import { Card } from "@/components/Card";
import { ErrorBadge, RouteBadge } from "@/components/Badge";
import { getCases } from "@/lib/data";

export default function ClaimsPage() {
  const cases = getCases();

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">File de revue</h1>
        <p className="mt-2 text-sm text-slate-600">
          Portail agent : les dossiers automatiques comme les dossiers transmis pour revue
          humaine ou revue fraude, avec les signaux qui ont motive chaque route.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        {cases.map((c) => (
          <Link key={c.claimId} href={`/claims/${c.claimId}`} className="block">
            <Card className="h-full transition hover:border-slate-400 hover:shadow-md">
              <div className="flex items-center justify-between">
                <h2 className="font-mono text-sm font-semibold text-slate-900">
                  {c.claimId}
                </h2>
                <RouteBadge route={c.route} />
              </div>
              <p className="mt-2 text-lg font-bold text-slate-900">{c.decision}</p>
              <p className="mt-1 text-sm text-slate-600">
                fraude {c.fraudScore.toFixed(2)} &middot; confiance {c.confidence.toFixed(2)}
              </p>
              <p className="mt-3 line-clamp-2 text-sm text-slate-500">{c.explanation}</p>
              {c.errorStates.length > 0 && (
                <div className="mt-3">
                  <ErrorBadge errorStates={c.errorStates} />
                </div>
              )}
            </Card>
          </Link>
        ))}
      </div>
    </div>
  );
}
