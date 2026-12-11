import { notFound } from "next/navigation";
import Link from "next/link";
import { Card } from "@/components/Card";
import { ErrorBadge, RouteBadge } from "@/components/Badge";
import { getCase, getCases } from "@/lib/data";

export function generateStaticParams() {
  return getCases().map((c) => ({ id: c.claimId }));
}

export default async function ClaimDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const claim = getCase(id);
  if (!claim) notFound();

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Link href="/claims" className="text-sm text-slate-500 hover:text-slate-800">
          &larr; File de revue
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3" data-demo="route-badge">
          <h1 className="font-mono text-xl font-bold text-slate-900">{claim.claimId}</h1>
          <RouteBadge route={claim.route} />
          <ErrorBadge errorStates={claim.errorStates} />
        </div>
      </div>

      <Card data-demo="decision-summary">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div>
            <div className="text-xs font-medium uppercase text-slate-500">Decision</div>
            <div className="text-lg font-bold text-slate-900">{claim.decision}</div>
          </div>
          <div>
            <div className="text-xs font-medium uppercase text-slate-500">Score fraude</div>
            <div className="text-lg font-bold text-slate-900">
              {claim.fraudScore.toFixed(2)}
            </div>
          </div>
          <div>
            <div className="text-xs font-medium uppercase text-slate-500">Confiance</div>
            <div className="text-lg font-bold text-slate-900">
              {claim.confidence.toFixed(2)}
            </div>
          </div>
          <div>
            <div className="text-xs font-medium uppercase text-slate-500">
              Montant eligible
            </div>
            <div className="text-lg font-bold text-slate-900">
              {claim.eligibleAmountEur !== null ? `${claim.eligibleAmountEur} EUR` : "--"}
            </div>
          </div>
        </div>
        <p className="mt-4 text-sm text-slate-700">{claim.explanation}</p>
      </Card>

      <Card data-demo="fraud-signals">
        <h2 className="mb-3 text-lg font-semibold text-slate-900">
          Signaux de fraude (jamais une preuve)
        </h2>
        {claim.fraudSignals.length === 0 ? (
          <p className="text-sm text-slate-500">Aucun signal de risque.</p>
        ) : (
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
            {claim.fraudSignals.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        )}
      </Card>

      <Card data-demo="citations">
        <h2 className="mb-3 text-lg font-semibold text-slate-900">
          Citations (resolues vers leur texte)
        </h2>
        {claim.citations.length === 0 ? (
          <p className="text-sm text-slate-500">Aucune citation.</p>
        ) : (
          <ul className="space-y-2 text-sm text-slate-700">
            {claim.citations.map((c) => (
              <li key={c.id} className="flex gap-2">
                <code className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-xs font-semibold text-slate-800">
                  {c.id}
                </code>
                <span>{c.text}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card data-demo="trace">
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Trace d&apos;execution</h2>
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-slate-900 text-white">
              <th className="border border-slate-200 p-2 text-left">Etape</th>
              <th className="border border-slate-200 p-2 text-left">Statut</th>
              <th className="border border-slate-200 p-2 text-left">Latence</th>
              <th className="border border-slate-200 p-2 text-left">Detail</th>
            </tr>
          </thead>
          <tbody>
            {claim.trace.map((step, i) => (
              <tr
                key={i}
                className={step.status === "error" ? "bg-rose-50" : "odd:bg-white even:bg-slate-50"}
              >
                <td className="border border-slate-200 p-2 font-mono text-xs">{step.name}</td>
                <td className="border border-slate-200 p-2">{step.status}</td>
                <td className="border border-slate-200 p-2">{step.latencyMs.toFixed(3)} ms</td>
                <td className="border border-slate-200 p-2 text-xs">{step.detail ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Card data-demo="letter">
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Lettre generee</h2>
        <pre className="whitespace-pre-wrap rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-sm text-slate-700">
          {claim.letter}
        </pre>
      </Card>
    </div>
  );
}
