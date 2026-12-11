// One claim, in processing order. Shared by the exported pages (/claims/[id]) and the
// live view of a claim submitted through the local API (/claim?id=...), so both look
// exactly the same. Pure rendering: no hooks, works as a server or client component.
import Link from "next/link";
import { Stamp } from "@/components/Stamp";
import { fileUrl } from "@/lib/files";
import {
  ATTACHMENT_LABEL,
  CLAUSE_TITLE,
  COVERAGE,
  ERROR_LABEL,
  INCIDENT_TYPE,
  RISK_LABEL,
  SOURCE_LABEL,
  caseNumber,
  evidenceAnchor,
  formatDate,
  formatEuro,
  stepLabel,
  storyOf,
  verdictOf,
} from "@/lib/labels";
import type { Attachment, CaseData, Evidence } from "@/types/case";

function StepHeading({ n, title, intro }: { n: number; title: string; intro: string }) {
  return (
    <div className="mb-6 grid grid-cols-[auto_1fr] gap-x-4">
      <span
        aria-hidden="true"
        className="row-span-2 flex h-11 w-11 items-center justify-center rounded-full bg-ink text-xl font-bold text-white"
      >
        {n}
      </span>
      <h2 className="text-2xl font-bold leading-tight">
        <span className="sr-only">Step {n}: </span>
        {title}
      </h2>
      <p className="mt-1 max-w-[65ch] text-ink-soft">{intro}</p>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="border-b border-rule/70 py-3 last:border-b-0">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd className="mt-0.5 font-bold">{children}</dd>
    </div>
  );
}

function AttachmentView({ a }: { a: Attachment }) {
  const label = ATTACHMENT_LABEL[a.kind] ?? "Attachment";
  return (
    <figure className="rounded-lg border border-rule bg-white p-3">
      {a.kind === "image" ? (
        // eslint-disable-next-line @next/next/no-img-element -- static export, synthetic SVG drawing
        <img src={fileUrl(a.url)} alt={`${label} sent by the policyholder (fictional illustration)`} className="w-full rounded" />
      ) : a.text ? (
        <pre className="overflow-x-auto whitespace-pre-wrap rounded bg-paper p-4 font-letter text-[0.95rem] leading-relaxed">
          {a.text}
        </pre>
      ) : (
        <a href={fileUrl(a.url)} className="font-bold underline underline-offset-4">
          Open {a.name}
        </a>
      )}
      <figcaption className="mt-2 text-sm text-ink-soft">
        {label} ({a.name})
      </figcaption>
    </figure>
  );
}

function sentSection(c: CaseData) {
  const input = c.input;
  if (!input) return <p>The original documents are not available for this claim.</p>;
  const hasQuote = input.attachments.some((a) => a.kind === "pdf");
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="rounded-lg bg-form p-5">
        <h3 className="font-bold">Claim form</h3>
        <dl className="mt-2">
          <Field label="Incident date">{formatDate(input.incidentDate)}</Field>
          <Field label="Incident type">{INCIDENT_TYPE[input.incidentType] ?? input.incidentType}</Field>
          <Field label="What the policyholder wrote">“{input.description}”</Field>
          <Field label="Amount claimed">{formatEuro(input.declaredAmountEur)}</Field>
          <Field label="The policy covers">
            {input.coverage.map((k) => COVERAGE[k] ?? k).join(", ")}
          </Field>
          <Field label="Policy deductible">{formatEuro(input.deductibleEur)}</Field>
        </dl>
      </div>
      <div className="grid content-start gap-4 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
        {input.attachments.map((a) => (
          <AttachmentView key={a.name} a={a} />
        ))}
        {!hasQuote && (
          <div className="flex min-h-32 items-center justify-center rounded-lg border-2 border-dashed border-wait p-5 text-center font-bold text-wait">
            No repair quote was provided.
          </div>
        )}
      </div>
    </div>
  );
}

const SOURCE_ORDER = ["form", "image", "pdf", "audio", "contract"];

function EvidenceItem({ e }: { e: Evidence }) {
  const clauseId = e.sourceType === "contract" ? e.sourceRef?.split("#")[1] : undefined;
  return (
    <li id={e.id} className="proof py-2">
      {clauseId ? (
        <>
          <span className="font-bold">
            Clause {clauseId}: {CLAUSE_TITLE[clauseId] ?? "policy clause"}
          </span>
          <span className="mt-1 block text-ink-soft">
            {e.claim.replace(/^[^:]+:\s*/, "")}
          </span>
        </>
      ) : (
        e.claim
      )}
      <a href="#step-3" className="back-to-reasons mt-1 text-sm font-bold underline underline-offset-4">
        Back to the reasons
      </a>
    </li>
  );
}

export function ClaimView({ c }: { c: CaseData }) {
  const story = storyOf(c);
  const verdict = verdictOf(c.decision, c.route);
  const risk = c.fraudRisk;
  const groups = SOURCE_ORDER.map((source) => ({
    source,
    items: c.evidences.filter((e) => e.sourceType === source),
  })).filter((g) => g.items.length > 0);

  return (
    <article className="flex flex-col gap-16">
      <header>
        <Link href="/" className="underline underline-offset-4">
          Back to all claims
        </Link>
        <p className="mt-6 font-bold text-ink-soft">Claim {caseNumber(c.claimId)}</p>
        <h1 className="mt-1 text-4xl font-bold leading-tight sm:text-5xl">{story.title}</h1>

        <div className="mt-8 grid gap-8 rounded-xl border-2 border-ink bg-white p-6 sm:p-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
          <div data-demo="route-badge" className="flex flex-col items-start gap-5">
            <p className="text-sm text-ink-soft">Outcome proposed by the system</p>
            <Stamp text={verdict.stamp} tone={verdict.tone} arrive className="text-2xl sm:text-3xl" />
            <p className="font-bold">{verdict.route}</p>
          </div>
          <div data-demo="decision-summary" className="flex flex-col gap-4">
            <dl className="grid grid-cols-2 gap-4">
              <div>
                <dt className="text-sm text-ink-soft">Amount paid</dt>
                <dd className="text-2xl font-bold">
                  {c.eligibleAmountEur !== null ? formatEuro(c.eligibleAmountEur) : "None for now"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-ink-soft">Risk level</dt>
                <dd className="text-2xl font-bold">{risk ? (RISK_LABEL[risk] ?? risk) : "—"}</dd>
              </div>
            </dl>
            <p>
              <span className="font-bold">
                {story.demo ? "What to notice. " : "In short. "}
              </span>
              {story.notice}
            </p>
            {c.errorStates.length > 0 && (
              <p className="rounded bg-paper p-3">
                <span className="font-bold">Flagged during processing: </span>
                {c.errorStates.map((e) => ERROR_LABEL[e] ?? e).join("; ")}
              </p>
            )}
          </div>
        </div>
      </header>

      <section aria-labelledby="step-1">
        <div id="step-1" className="scroll-mt-6">
          <StepHeading
            n={1}
            title="What the policyholder sent"
            intro="The documents exactly as they arrived, before any processing."
          />
        </div>
        {sentSection(c)}
      </section>

      <section aria-labelledby="step-2">
        <div id="step-2" className="scroll-mt-6">
          <StepHeading
            n={2}
            title="What the system noted"
            intro="Each document is read separately and reduced to short notes. The decision-maker only ever sees these notes, never the files."
          />
        </div>
        <div className="grid gap-6 md:grid-cols-2">
          {groups.map((g) => (
            <div key={g.source} className="rounded-lg border border-rule bg-white p-5">
              <h3 className="font-bold">
                {g.source === "contract" ? "Policy clauses found" : `Read from: ${SOURCE_LABEL[g.source] ?? g.source}`}
              </h3>
              <ul className="mt-2 divide-y divide-rule/70">
                {g.items.map((e) => (
                  <EvidenceItem key={e.id} e={e} />
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section aria-labelledby="step-3">
        <div id="step-3" className="scroll-mt-6">
          <StepHeading
            n={3}
            title="The decision and its reasons"
            intro="Each reason points to a note from step 2. Click “See the proof” to highlight it."
          />
        </div>
        <div className="grid gap-6 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
          <div data-demo="citations" className="rounded-lg border border-rule bg-white p-5">
            <p className="max-w-[65ch] text-lg">{c.explanation}</p>
            <h3 className="mt-6 font-bold">The reasons given</h3>
            <ul className="mt-2 divide-y divide-rule/70">
              {c.citations.map((cit) => (
                <li key={cit.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-baseline sm:justify-between sm:gap-6">
                  <span>
                    <span className="font-bold">
                      {cit.kind === "clause"
                        ? `Clause ${cit.id}: ${CLAUSE_TITLE[cit.id] ?? "policy clause"}`
                        : `${SOURCE_LABEL[c.evidences.find((e) => e.id === cit.id)?.sourceType ?? ""] ?? "Document"}: `}
                    </span>
                    {cit.kind === "evidence" && cit.text}
                  </span>
                  <a
                    href={`#${evidenceAnchor(cit.id)}`}
                    className="shrink-0 font-bold underline underline-offset-4"
                  >
                    See the proof
                  </a>
                </li>
              ))}
            </ul>
          </div>
          <div data-demo="fraud-signals" className="self-start rounded-lg border border-rule bg-white p-5">
            <h3 className="font-bold">Points to check</h3>
            {c.fraudSignals.length === 0 ? (
              <p className="mt-2 text-ink-soft">No risk points were found in this claim.</p>
            ) : (
              <>
                <ul className="mt-3 flex list-disc flex-col gap-2 pl-5">
                  {c.fraudSignals.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
                <p className="mt-4 rounded bg-paper p-3 text-sm">
                  These are signals, not proof. The system never concludes that there is fraud:
                  it asks an expert to check.
                </p>
              </>
            )}
          </div>
        </div>
      </section>

      <section aria-labelledby="step-4">
        <div id="step-4" className="scroll-mt-6">
          <StepHeading
            n={4}
            title="The letter drafted for the policyholder"
            intro="A draft, checked by a claims handler before it is sent."
          />
        </div>
        <div className="max-w-3xl rounded-sm border border-rule bg-white px-8 py-10 shadow-[0_1px_0_var(--color-rule),0_8px_0_-4px_white,0_9px_0_-4px_var(--color-rule)] sm:px-14">
          <p className="whitespace-pre-line font-letter text-lg leading-relaxed">{c.letter}</p>
        </div>
      </section>

      <details className="rounded-lg border border-rule bg-white p-5">
        <summary className="cursor-pointer font-bold">
          Technical details: the processing steps, in order
        </summary>
        <ol className="mt-4 divide-y divide-rule/70">
          {c.trace.map((step, i) => (
            <li key={`${step.name}-${i}`} className="flex flex-wrap justify-between gap-x-6 gap-y-1 py-2">
              <span>
                {stepLabel(step.name)}
                {step.detail && <span className="block text-sm text-ink-soft">{step.detail}</span>}
              </span>
              <span className={step.status === "ok" ? "text-ok" : "font-bold text-no"}>
                {step.status === "ok" ? "Done" : "Failed, flagged"} in {step.latencyMs < 1 ? "under 1" : step.latencyMs.toFixed(0)} ms
              </span>
            </li>
          ))}
        </ol>
      </details>
    </article>
  );
}
