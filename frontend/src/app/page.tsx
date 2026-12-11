import { Card, StatTile } from "@/components/Card";
import { PassBadge } from "@/components/Badge";
import { getMetrics } from "@/lib/data";

const BUCKETS = ["low", "unknown", "high"] as const;

export default function DashboardPage() {
  const metrics = getMetrics();

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Tableau de bord d&apos;evaluation</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          <strong>Dev set uniquement.</strong> Les 4 cas ci-dessous sont les seules donnees
          labelisees de cette session, utilisees pendant tout le developpement -- pas un
          held-out set separe. Voir{" "}
          <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">results/report.md</code>{" "}
          et <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">docs/limits.md</code>.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5" data-demo="stat-tiles">
        <StatTile
          label="Exactitude decision"
          value={`${(metrics.decision_accuracy * 100).toFixed(0)}%`}
        />
        <StatTile
          label="Exactitude routage"
          value={`${(metrics.route_accuracy * 100).toFixed(0)}%`}
        />
        <StatTile
          label="Exactitude risque fraude"
          value={`${(metrics.fraud_confusion_accuracy * 100).toFixed(0)}%`}
        />
        <StatTile
          label="Citation invalide"
          value={`${(metrics.invalid_citation_rate * 100).toFixed(0)}%`}
          hint="doit etre 0%"
        />
        <StatTile
          label="Latence moyenne"
          value={`${metrics.latency_mean_ms.toFixed(2)} ms`}
          hint="sans appel LLM/reseau"
        />
      </div>

      <Card data-demo="confusion-matrix">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">
          Matrice de confusion (risque de fraude)
        </h2>
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr>
              <th className="border border-slate-200 bg-slate-900 p-2 text-left text-white">
                attendu \ predit
              </th>
              {BUCKETS.map((b) => (
                <th
                  key={b}
                  className="border border-slate-200 bg-slate-900 p-2 text-center text-white"
                >
                  {b}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {BUCKETS.map((expected) => {
              const row = metrics.fraud_confusion_matrix[expected] ?? {};
              return (
                <tr key={expected}>
                  <th className="border border-slate-200 bg-slate-50 p-2 text-left font-medium">
                    {expected}
                  </th>
                  {BUCKETS.map((predicted) => (
                    <td key={predicted} className="border border-slate-200 p-2 text-center">
                      {row[predicted] ?? 0}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>

      <Card data-demo="perturbations">
        <h2 className="mb-4 text-lg font-semibold text-slate-900">
          Perturbations (variantes du dev set)
        </h2>
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="bg-slate-900 text-white">
              <th className="border border-slate-200 p-2 text-left">Perturbation</th>
              <th className="border border-slate-200 p-2 text-left">Decision</th>
              <th className="border border-slate-200 p-2 text-left">Route</th>
              <th className="border border-slate-200 p-2 text-left">Etats d&apos;erreur</th>
              <th className="border border-slate-200 p-2 text-left">Resultat</th>
            </tr>
          </thead>
          <tbody>
            {metrics.perturbations.map((p) => (
              <tr key={p.name} className="odd:bg-white even:bg-slate-50">
                <td className="border border-slate-200 p-2 font-mono text-xs">{p.name}</td>
                <td className="border border-slate-200 p-2">{p.decision}</td>
                <td className="border border-slate-200 p-2">{p.route}</td>
                <td className="border border-slate-200 p-2">
                  {p.error_states.join(", ") || "-"}
                </td>
                <td className="border border-slate-200 p-2">
                  <PassBadge passed={p.passed} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-slate-500">
          Precision/rappel/F1 ne sont pas calcules a 4 cas labelises : a cette echelle ce
          serait un ratio de petits entiers qui parait plus rigoureux qu&apos;il ne l&apos;est.
          La matrice ci-dessus est la version honnete de la meme information.
        </p>
      </Card>
    </div>
  );
}
