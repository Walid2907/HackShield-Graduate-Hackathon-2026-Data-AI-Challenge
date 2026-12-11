// One claim, in processing order. Shared by the exported pages (/claims/[id]) and the
// live view of a claim submitted through the local API (/dossier?id=...), so both look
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
        <span className="sr-only">Étape {n} : </span>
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
  const label = ATTACHMENT_LABEL[a.kind] ?? "Pièce jointe";
  return (
    <figure className="rounded-lg border border-rule bg-white p-3">
      {a.kind === "image" ? (
        // eslint-disable-next-line @next/next/no-img-element -- static export, synthetic SVG drawing
        <img src={fileUrl(a.url)} alt={`${label} envoyée par l'assuré (illustration fictive)`} className="w-full rounded" />
      ) : a.text ? (
        <pre className="overflow-x-auto whitespace-pre-wrap rounded bg-paper p-4 font-letter text-[0.95rem] leading-relaxed">
          {a.text}
        </pre>
      ) : (
        <a href={fileUrl(a.url)} className="font-bold underline underline-offset-4">
          Ouvrir {a.name}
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
  if (!input) return <p>Les pièces d&apos;origine ne sont pas disponibles pour ce dossier.</p>;
  const hasQuote = input.attachments.some((a) => a.kind === "pdf");
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="rounded-lg bg-form p-5">
        <h3 className="font-bold">Formulaire de déclaration</h3>
        <dl className="mt-2">
          <Field label="Date de l'accident">{formatDate(input.incidentDate)}</Field>
          <Field label="Type de sinistre">{INCIDENT_TYPE[input.incidentType] ?? input.incidentType}</Field>
          <Field label="Récit de l'assuré">« {input.description} »</Field>
          <Field label="Montant demandé">{formatEuro(input.declaredAmountEur)}</Field>
          <Field label="Le contrat couvre">
            {input.coverage.map((k) => COVERAGE[k] ?? k).join(", ")}
          </Field>
          <Field label="Franchise du contrat">{formatEuro(input.deductibleEur)}</Field>
        </dl>
      </div>
      <div className="grid content-start gap-4 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
        {input.attachments.map((a) => (
          <AttachmentView key={a.name} a={a} />
        ))}
        {!hasQuote && (
          <div className="flex min-h-32 items-center justify-center rounded-lg border-2 border-dashed border-wait p-5 text-center font-bold text-wait">
            Aucun devis de réparation n&apos;a été fourni.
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
            Article {clauseId} : {CLAUSE_TITLE[clauseId] ?? "clause du contrat"}
          </span>
          <span lang="en" className="mt-1 block text-ink-soft">
            {e.claim.replace(/^[^:]+:\s*/, "")}
          </span>
        </>
      ) : (
        e.claim
      )}
      <a href="#etape-3" className="back-to-reasons mt-1 text-sm font-bold underline underline-offset-4">
        Revenir aux raisons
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
          Retour aux dossiers
        </Link>
        <p className="mt-6 font-bold text-ink-soft">Dossier {caseNumber(c.claimId)}</p>
        <h1 className="mt-1 text-4xl font-bold leading-tight sm:text-5xl">{story.title}</h1>

        <div className="mt-8 grid gap-8 rounded-xl border-2 border-ink bg-white p-6 sm:p-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
          <div data-demo="route-badge" className="flex flex-col items-start gap-5">
            <p className="text-sm text-ink-soft">Résultat proposé par le système</p>
            <Stamp text={verdict.stamp} tone={verdict.tone} arrive className="text-2xl sm:text-3xl" />
            <p className="font-bold">{verdict.route}</p>
          </div>
          <div data-demo="decision-summary" className="flex flex-col gap-4">
            <dl className="grid grid-cols-2 gap-4">
              <div>
                <dt className="text-sm text-ink-soft">Montant remboursé</dt>
                <dd className="text-2xl font-bold">
                  {c.eligibleAmountEur !== null ? formatEuro(c.eligibleAmountEur) : "Aucun pour l'instant"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-ink-soft">Niveau de risque</dt>
                <dd className="text-2xl font-bold">{risk ? (RISK_LABEL[risk] ?? risk) : "—"}</dd>
              </div>
            </dl>
            <p>
              <span className="font-bold">
                {story.demo ? "Ce qu'il faut remarquer. " : "En résumé. "}
              </span>
              {story.notice}
            </p>
            {c.errorStates.length > 0 && (
              <p className="rounded bg-paper p-3">
                <span className="font-bold">Signalé pendant le traitement : </span>
                {c.errorStates.map((e) => ERROR_LABEL[e] ?? e).join(" ; ")}
              </p>
            )}
          </div>
        </div>
      </header>

      <section aria-labelledby="etape-1">
        <div id="etape-1" className="scroll-mt-6">
          <StepHeading
            n={1}
            title="Ce que l'assuré a envoyé"
            intro="Les pièces telles qu'elles sont arrivées, avant tout traitement."
          />
        </div>
        {sentSection(c)}
      </section>

      <section aria-labelledby="etape-2">
        <div id="etape-2" className="scroll-mt-6">
          <StepHeading
            n={2}
            title="Ce que le système en a retenu"
            intro="Chaque pièce est lue séparément et réduite à des notes courtes. Le décideur ne verra que ces notes, jamais les fichiers."
          />
        </div>
        <div className="grid gap-6 md:grid-cols-2">
          {groups.map((g) => (
            <div key={g.source} className="rounded-lg border border-rule bg-white p-5">
              <h3 className="font-bold">
                {g.source === "contract" ? "Articles du contrat retrouvés" : `Lu dans : ${SOURCE_LABEL[g.source] ?? g.source}`}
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

      <section aria-labelledby="etape-3">
        <div id="etape-3" className="scroll-mt-6">
          <StepHeading
            n={3}
            title="La décision et ses raisons"
            intro="Chaque raison renvoie à une note de l'étape 2. Cliquez sur « Voir la preuve » pour la surligner."
          />
        </div>
        <div className="grid gap-6 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
          <div data-demo="citations" className="rounded-lg border border-rule bg-white p-5">
            <p className="max-w-[65ch] text-lg">{c.explanation}</p>
            <h3 className="mt-6 font-bold">Les raisons citées</h3>
            <ul className="mt-2 divide-y divide-rule/70">
              {c.citations.map((cit) => (
                <li key={cit.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-baseline sm:justify-between sm:gap-6">
                  <span>
                    <span className="font-bold">
                      {cit.kind === "clause"
                        ? `Article ${cit.id} : ${CLAUSE_TITLE[cit.id] ?? "clause du contrat"}`
                        : `${SOURCE_LABEL[c.evidences.find((e) => e.id === cit.id)?.sourceType ?? ""] ?? "Pièce"} : `}
                    </span>
                    {cit.kind === "evidence" && cit.text}
                  </span>
                  <a
                    href={`#${evidenceAnchor(cit.id)}`}
                    className="shrink-0 font-bold underline underline-offset-4"
                  >
                    Voir la preuve
                  </a>
                </li>
              ))}
            </ul>
          </div>
          <div data-demo="fraud-signals" className="self-start rounded-lg border border-rule bg-white p-5">
            <h3 className="font-bold">Points à vérifier</h3>
            {c.fraudSignals.length === 0 ? (
              <p className="mt-2 text-ink-soft">Aucun point de risque relevé dans ce dossier.</p>
            ) : (
              <>
                <ul className="mt-3 flex list-disc flex-col gap-2 pl-5">
                  {c.fraudSignals.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
                <p className="mt-4 rounded bg-paper p-3 text-sm">
                  Ce sont des signaux, pas des preuves. Le système ne conclut jamais à une fraude :
                  il demande à un expert de vérifier.
                </p>
              </>
            )}
          </div>
        </div>
      </section>

      <section aria-labelledby="etape-4">
        <div id="etape-4" className="scroll-mt-6">
          <StepHeading
            n={4}
            title="La lettre préparée pour l'assuré"
            intro="Un brouillon, relu par un gestionnaire avant envoi."
          />
        </div>
        <div className="max-w-3xl rounded-sm border border-rule bg-white px-8 py-10 shadow-[0_1px_0_var(--color-rule),0_8px_0_-4px_white,0_9px_0_-4px_var(--color-rule)] sm:px-14">
          <p className="whitespace-pre-line font-letter text-lg leading-relaxed">{c.letter}</p>
        </div>
      </section>

      <details className="rounded-lg border border-rule bg-white p-5">
        <summary className="cursor-pointer font-bold">
          Détails techniques : les étapes du traitement, dans l&apos;ordre
        </summary>
        <ol className="mt-4 divide-y divide-rule/70">
          {c.trace.map((step, i) => (
            <li key={`${step.name}-${i}`} className="flex flex-wrap justify-between gap-x-6 gap-y-1 py-2">
              <span>
                {stepLabel(step.name)}
                {step.detail && <span className="block text-sm text-ink-soft">{step.detail}</span>}
              </span>
              <span className={step.status === "ok" ? "text-ok" : "font-bold text-no"}>
                {step.status === "ok" ? "Réussi" : "Échec, signalé"} en {step.latencyMs < 1 ? "moins d'une" : step.latencyMs.toFixed(0)} ms
              </span>
            </li>
          ))}
        </ol>
      </details>
    </article>
  );
}
