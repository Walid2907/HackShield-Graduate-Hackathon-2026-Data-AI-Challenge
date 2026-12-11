import Link from "next/link";
import { getMetrics } from "@/lib/data";
import { caseNumber, ERROR_LABEL, verdictOf } from "@/lib/labels";
import type { Decision, Route } from "@/types/case";

const DECISION: Record<string, string> = {
  covered: "Covered",
  not_covered: "Not covered",
  undetermined: "Pending",
};
const ROUTE: Record<string, string> = {
  automatic: "Automatic",
  human_review: "Claims handler",
  fraud_review: "Expert",
};
const RISK: Record<string, string> = { low: "Low", unknown: "Cannot assess", high: "High" };
const RISKS = ["low", "unknown", "high"] as const;

const TRAPS: Record<string, { what: string; expected: string }> = {
  removed_attachment: {
    what: "We remove the quote from claim 1.",
    expected: "The system must not pay out blindly: it must hand over to a claims handler.",
  },
  shifted_date: {
    what: "We move claim 1's incident date after the quote date.",
    expected: "The system must notice that the dates no longer add up and have a human check.",
  },
  invented_citation: {
    what: "We slip an invented reference into the decision's reasoning.",
    expected: "The reasoning must be rejected, the rejection must stay visible, and a human must take over the claim.",
  },
};

const GUARANTEES = [
  {
    title: "The decision-maker never sees the files",
    text: "It only works from the notes taken from the documents. A test runs it with every file deleted.",
  },
  {
    title: "Every sentence cites its source",
    text: "A note or a policy clause. An unknown reference gets the decision rejected; it is redone at most twice, then handed to a human.",
  },
  {
    title: "A risk score is never proof",
    text: "The system talks about points to check and hands over to an expert. A missing document is never counted as a sign of fraud.",
  },
  {
    title: "Errors stay visible",
    text: "An unreadable document or a rejected reasoning is recorded in the claim, never silently fixed.",
  },
  {
    title: "Nothing goes to the internet",
    text: "Everything runs on one computer, with fictional data. The same claims always give the same results.",
  },
];

export default function TrustPage() {
  const m = getMetrics();
  const right = m.cases.filter((c) => c.decision_ok && c.route_ok && c.fraud_risk_ok).length;
  const trapsPassed = m.perturbations.filter((p) => p.passed).length;

  return (
    <div className="flex flex-col gap-16">
      <header className="max-w-3xl">
        <h1 className="text-4xl font-bold leading-tight sm:text-5xl">Can you trust it?</h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          What we checked, how, and what has not been checked yet.
        </p>
      </header>

      <section aria-labelledby="results" data-demo="stat-tiles">
        <h2 id="results" className="text-3xl font-bold">
          {right} of {m.cases.length} claims handled as expected
        </h2>
        <p className="mt-2 max-w-[65ch] text-ink-soft">
          For each claim, the hackathon brief sets the result to reach. Here is what was expected
          and what the system answered. No invented reference in the reasoning
          ({(m.invalid_citation_rate * 100).toFixed(0)}%), and about{" "}
          {Math.max(1, Math.round(m.latency_mean_ms))} millisecond per claim.
        </p>
        <div className="mt-6 overflow-x-auto rounded-lg border border-rule bg-white">
          <table className="w-full min-w-[40rem] border-collapse text-left">
            <caption className="sr-only">Expected and actual result for each claim</caption>
            <thead className="bg-form">
              <tr>
                <th scope="col" className="p-3">Claim</th>
                <th scope="col" className="p-3">Expected decision</th>
                <th scope="col" className="p-3">System decision</th>
                <th scope="col" className="p-3">Expected route</th>
                <th scope="col" className="p-3">System route</th>
                <th scope="col" className="p-3">Match</th>
              </tr>
            </thead>
            <tbody>
              {m.cases.map((c) => {
                const ok = c.decision_ok && c.route_ok && c.fraud_risk_ok;
                return (
                  <tr key={c.claim_id} className="border-t border-rule">
                    <th scope="row" className="p-3">
                      <Link href={`/claims/${c.claim_id}`} className="underline underline-offset-4">
                        Claim {caseNumber(c.claim_id)}
                      </Link>
                    </th>
                    <td className="p-3">{DECISION[c.decision_expected] ?? c.decision_expected}</td>
                    <td className="p-3 font-bold">{DECISION[c.decision] ?? c.decision}</td>
                    <td className="p-3">{ROUTE[c.route_expected] ?? c.route_expected}</td>
                    <td className="p-3 font-bold">{ROUTE[c.route] ?? c.route}</td>
                    <td className={`p-3 font-bold ${ok ? "text-ok" : "text-no"}`}>{ok ? "Yes" : "No"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="traps" data-demo="perturbations">
        <h2 id="traps" className="text-3xl font-bold">
          {trapsPassed} of {m.perturbations.length} traps caught
        </h2>
        <p className="mt-2 max-w-[65ch] text-ink-soft">
          We deliberately damaged claims to see whether the system can be fooled.
        </p>
        <ul className="mt-6 grid gap-6 md:grid-cols-3">
          {m.perturbations.map((p) => {
            const trap = TRAPS[p.name];
            const v = verdictOf(p.decision as Decision, p.route as Route);
            return (
              <li key={p.name} className="flex flex-col gap-3 rounded-lg border border-rule bg-white p-5">
                <p className="text-lg font-bold">{trap?.what ?? p.name}</p>
                {trap && <p className="text-ink-soft">Expected: {trap.expected}</p>}
                <p>
                  Got: {DECISION[p.decision] ?? p.decision}, {v.route.toLowerCase()}
                  {p.error_states.length > 0 &&
                    `, flagged as “${p.error_states.map((e) => ERROR_LABEL[e] ?? e).join(", ")}”`}
                  .
                </p>
                <p className={`mt-auto font-bold ${p.passed ? "text-ok" : "text-no"}`}>
                  {p.passed ? "Trap caught" : "Trap missed"}
                </p>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-labelledby="guarantees">
        <h2 id="guarantees" className="text-3xl font-bold">
          What the system never does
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

      <section aria-labelledby="risk" data-demo="confusion-matrix">
        <h2 id="risk" className="text-3xl font-bold">
          The risk level, claim by claim
        </h2>
        <p className="mt-2 max-w-[65ch] text-ink-soft">
          Each cell counts claims. Read a row: the claim&apos;s real risk level, and the column the
          system put it in. Anything off the diagonal would be a mistake.
        </p>
        <div className="mt-6 inline-block overflow-x-auto rounded-lg border border-rule bg-white">
          <table className="border-collapse text-center">
            <caption className="sr-only">Real risk level compared with the estimated level</caption>
            <thead className="bg-form">
              <tr>
                <th scope="col" className="p-3 text-left">Real risk</th>
                {RISKS.map((r) => (
                  <th key={r} scope="col" className="p-3">
                    Estimated: {RISK[r].toLowerCase()}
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

      <section aria-labelledby="limits" className="max-w-3xl rounded-lg border-2 border-wait bg-white p-6">
        <h2 id="limits" className="text-2xl font-bold">
          What is not proven yet
        </h2>
        <ul className="mt-4 flex list-disc flex-col gap-2 pl-5">
          <li>
            These results cover only 4 claims, the ones used while building the system. A real
            test needs claims the system has never seen.
          </li>
          <li>The photos are fictional drawings, not real photos of cars.</li>
          <li>Voice recordings are not analysed yet.</li>
          <li>
            The final decision stays with a human: the system proposes, the claims handler
            approves.
          </li>
        </ul>
      </section>
    </div>
  );
}
