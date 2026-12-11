import Link from "next/link";
import { getMetrics } from "@/lib/data";
import { caseNumber, ERROR_LABEL, verdictOf } from "@/lib/labels";
import type { Decision, Route } from "@/types/case";

const DECISION: Record<string, string> = {
  covered: "Pris en charge",
  not_covered: "Non couvert",
  undetermined: "En attente",
};
const ROUTE: Record<string, string> = {
  automatic: "Automatique",
  human_review: "Gestionnaire",
  fraud_review: "Expert",
};
const RISK: Record<string, string> = { low: "Faible", unknown: "Non évaluable", high: "Élevé" };
const RISKS = ["low", "unknown", "high"] as const;

const TRAPS: Record<string, { what: string; expected: string }> = {
  removed_attachment: {
    what: "On retire le devis du dossier 1.",
    expected: "Le système ne doit pas rembourser à l'aveugle : il doit passer la main à un gestionnaire.",
  },
  shifted_date: {
    what: "On place la date de l'accident du dossier 1 après la date du devis.",
    expected: "Le système doit remarquer que les dates ne collent plus et faire vérifier par un humain.",
  },
  invented_citation: {
    what: "On glisse une référence inventée dans la justification de la décision.",
    expected: "La justification doit être rejetée, le rejet doit rester visible, et un humain doit reprendre le dossier.",
  },
};

const GUARANTEES = [
  {
    title: "Le décideur ne voit jamais les fichiers",
    text: "Il ne travaille que sur les notes extraites des pièces. Un test le fait tourner avec tous les fichiers supprimés.",
  },
  {
    title: "Chaque phrase cite sa source",
    text: "Une note ou un article du contrat. Une référence inconnue fait rejeter la décision, qui est refaite au plus deux fois, puis confiée à un humain.",
  },
  {
    title: "Un score de risque n'est jamais une preuve",
    text: "Le système parle de points à vérifier et transmet à un expert. Une pièce manquante n'est jamais comptée comme un signe de fraude.",
  },
  {
    title: "Les erreurs restent visibles",
    text: "Une pièce illisible ou une justification rejetée est notée dans le dossier, jamais corrigée en silence.",
  },
  {
    title: "Rien ne part sur internet",
    text: "Tout tourne sur un seul ordinateur, avec des données fictives. Les mêmes dossiers donnent toujours les mêmes résultats.",
  },
];

export default function TrustPage() {
  const m = getMetrics();
  const right = m.cases.filter((c) => c.decision_ok && c.route_ok && c.fraud_risk_ok).length;
  const trapsPassed = m.perturbations.filter((p) => p.passed).length;

  return (
    <div className="flex flex-col gap-16">
      <header className="max-w-3xl">
        <h1 className="text-4xl font-bold leading-tight sm:text-5xl">Peut-on s&apos;y fier ?</h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Ce que nous avons vérifié, comment, et ce qui ne l&apos;est pas encore.
        </p>
      </header>

      <section aria-labelledby="resultats" data-demo="stat-tiles">
        <h2 id="resultats" className="text-3xl font-bold">
          {right} dossiers sur {m.cases.length} traités comme attendu
        </h2>
        <p className="mt-2 max-w-[65ch] text-ink-soft">
          Pour chaque dossier, le sujet du hackathon fixe le résultat à obtenir. Voici ce qui
          était attendu et ce que le système a répondu. Aucune référence inventée dans les
          justifications ({(m.invalid_citation_rate * 100).toFixed(0)} %), et environ{" "}
          {Math.max(1, Math.round(m.latency_mean_ms))} milliseconde par dossier.
        </p>
        <div className="mt-6 overflow-x-auto rounded-lg border border-rule bg-white">
          <table className="w-full min-w-[40rem] border-collapse text-left">
            <caption className="sr-only">Résultat attendu et résultat obtenu pour chaque dossier</caption>
            <thead className="bg-form">
              <tr>
                <th scope="col" className="p-3">Dossier</th>
                <th scope="col" className="p-3">Décision attendue</th>
                <th scope="col" className="p-3">Décision du système</th>
                <th scope="col" className="p-3">Orientation attendue</th>
                <th scope="col" className="p-3">Orientation du système</th>
                <th scope="col" className="p-3">Conforme</th>
              </tr>
            </thead>
            <tbody>
              {m.cases.map((c) => {
                const ok = c.decision_ok && c.route_ok && c.fraud_risk_ok;
                return (
                  <tr key={c.claim_id} className="border-t border-rule">
                    <th scope="row" className="p-3">
                      <Link href={`/claims/${c.claim_id}`} className="underline underline-offset-4">
                        Dossier {caseNumber(c.claim_id)}
                      </Link>
                    </th>
                    <td className="p-3">{DECISION[c.decision_expected] ?? c.decision_expected}</td>
                    <td className="p-3 font-bold">{DECISION[c.decision] ?? c.decision}</td>
                    <td className="p-3">{ROUTE[c.route_expected] ?? c.route_expected}</td>
                    <td className="p-3 font-bold">{ROUTE[c.route] ?? c.route}</td>
                    <td className={`p-3 font-bold ${ok ? "text-ok" : "text-no"}`}>{ok ? "Oui" : "Non"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="pieges" data-demo="perturbations">
        <h2 id="pieges" className="text-3xl font-bold">
          {trapsPassed} pièges sur {m.perturbations.length} déjoués
        </h2>
        <p className="mt-2 max-w-[65ch] text-ink-soft">
          Nous avons volontairement abîmé des dossiers pour voir si le système se laisse piéger.
        </p>
        <ul className="mt-6 grid gap-6 md:grid-cols-3">
          {m.perturbations.map((p) => {
            const trap = TRAPS[p.name];
            const v = verdictOf(p.decision as Decision, p.route as Route);
            return (
              <li key={p.name} className="flex flex-col gap-3 rounded-lg border border-rule bg-white p-5">
                <p className="text-lg font-bold">{trap?.what ?? p.name}</p>
                {trap && <p className="text-ink-soft">Attendu : {trap.expected}</p>}
                <p>
                  Obtenu : {DECISION[p.decision] ?? p.decision}, {v.route.toLowerCase()}
                  {p.error_states.length > 0 &&
                    `, avec le signalement « ${p.error_states.map((e) => ERROR_LABEL[e] ?? e).join(", ")} »`}
                  .
                </p>
                <p className={`mt-auto font-bold ${p.passed ? "text-ok" : "text-no"}`}>
                  {p.passed ? "Piège déjoué" : "Piège non déjoué"}
                </p>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-labelledby="garanties">
        <h2 id="garanties" className="text-3xl font-bold">
          Ce que le système s&apos;interdit
        </h2>
        <ul className="mt-6 grid gap-x-10 gap-y-6 md:grid-cols-2">
          {GUARANTEES.map((g) => (
            <li key={g.title} className="border-l-4 border-ink pl-4">
              <h3 className="text-lg font-bold">{g.title}</h3>
              <p className="mt-1 text-ink-soft">{g.text}</p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="risque" data-demo="confusion-matrix">
        <h2 id="risque" className="text-3xl font-bold">
          Le niveau de risque, dossier par dossier
        </h2>
        <p className="mt-2 max-w-[65ch] text-ink-soft">
          Chaque case compte les dossiers. Lisez une ligne : le niveau de risque réel du dossier,
          et dans quelle colonne le système l&apos;a classé. Tout ce qui est hors de la diagonale
          serait une erreur.
        </p>
        <div className="mt-6 inline-block overflow-x-auto rounded-lg border border-rule bg-white">
          <table className="border-collapse text-center">
            <caption className="sr-only">Niveau de risque réel comparé au niveau estimé</caption>
            <thead className="bg-form">
              <tr>
                <th scope="col" className="p-3 text-left">Risque réel</th>
                {RISKS.map((r) => (
                  <th key={r} scope="col" className="p-3">
                    Estimé : {RISK[r].toLowerCase()}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {RISKS.map((real) => (
                <tr key={real} className="border-t border-rule">
                  <th scope="row" className="p-3 text-left">{RISK[real]}</th>
                  {RISKS.map((est) => {
                    const n = m.fraud_confusion_matrix[real]?.[est] ?? 0;
                    return (
                      <td
                        key={est}
                        className={`p-3 text-xl font-bold ${real === est ? "bg-form" : ""} ${n === 0 ? "text-rule" : ""}`}
                      >
                        {n}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="limites" className="max-w-3xl rounded-lg border-2 border-wait bg-white p-6">
        <h2 id="limites" className="text-2xl font-bold">
          Ce qui n&apos;est pas encore prouvé
        </h2>
        <ul className="mt-4 flex list-disc flex-col gap-2 pl-5">
          <li>
            Ces résultats portent sur 4 dossiers seulement, ceux qui ont servi pendant la
            construction. Un vrai test demande des dossiers que le système n&apos;a jamais vus.
          </li>
          <li>Les photos sont des dessins fictifs, pas de vraies photos de voitures.</li>
          <li>Les enregistrements vocaux ne sont pas encore analysés.</li>
          <li>
            La décision finale reste celle d&apos;un humain : le système propose, le gestionnaire
            valide.
          </li>
        </ul>
      </section>
    </div>
  );
}
