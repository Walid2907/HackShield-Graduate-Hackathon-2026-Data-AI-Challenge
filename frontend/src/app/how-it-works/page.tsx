import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "How a claim is processed, VeriClaim" };

type Engine = "rules" | "rules+model" | "none";

interface Branch {
  title: string;
  text: string;
  file?: string;
  engine?: Engine;
}

interface Stage {
  title: string;
  text: string;
  file: string;
  engine: Engine;
  branches?: Branch[];
  exit?: string;
  boundary?: boolean;
}

const ENGINE_LABEL: Record<Engine, string> = {
  rules: "Fixed rules",
  "rules+model": "Fixed rules, local model as an option",
  none: "Not handled yet",
};

// The real order of backend/vericlaim/orchestrator.py. Every step is code; the optional
// local models only ever replace a step's author, never the checks around it.
const STAGES: Stage[] = [
  {
    title: "The claim arrives",
    text: "Three ways in, one processing chain behind them. Every claim becomes a folder on disk: the declaration (claim.json) and its attachments.",
    file: "api.py, data/inbox/",
    engine: "rules",
    branches: [
      {
        title: "Through this site",
        text: "The “Submit a claim” page sends the declaration and files to the local analysis service, which stores them in data/inbox.",
        file: "api.py",
      },
      {
        title: "A folder dropped by hand",
        text: "A folder copied into data/inbox (claim.json and documents) is picked up as it is.",
        file: "data/inbox/",
      },
      {
        title: "The test set",
        text: "The 4 fictional claims from the brief, whose expected result is known.",
        file: "data/synthetic-dataset/",
      },
    ],
  },
  {
    title: "Input check",
    text: "Is the claim readable and complete? Required fields, a known policy, the documents present, accepted file types.",
    file: "ingest.py",
    engine: "rules",
    exit: "Unreadable claim: state “invalid_input”, the claim goes to a claims handler with a holding letter. The chain never crashes.",
  },
  {
    title: "Every document is read, all at once",
    text: "Specialised readers work in parallel. Each one reduces its document to short notes, with exactly where it read them and how certain it is.",
    file: "agents/",
    engine: "rules+model",
    branches: [
      { title: "Form", text: "Date, incident type, description, amount claimed, policy cover and deductible.", file: "form.py", engine: "rules" },
      { title: "Photos", text: "Drawings are read by rules. What the rules cannot read (real photos, unknown drawings) goes to the local vision model; without it, the photo is flagged as unread.", file: "image.py", engine: "rules+model" },
      { title: "Quote", text: "Amount, date, reference and repaired area.", file: "document.py", engine: "rules" },
      { title: "Voice recording", text: "Recognised and flagged as unread: never mistaken for a photo.", file: "audio.py", engine: "none" },
    ],
    exit: "Unreadable document: state “extraction_failed”, visible on the decision. The other documents carry on.",
  },
  {
    title: "The evidence notebook",
    text: "All the notes are gathered into one notebook (the EvidenceStore), in the format set by the brief. This is the system's boundary: everything after it sees only this notebook, never the files.",
    file: "schemas.py",
    engine: "rules",
    boundary: true,
  },
  {
    title: "Two checks, in parallel",
    text: "The notebook is re-read from two angles at the same time.",
    file: "fraud.py, consistency.py",
    engine: "rules",
    branches: [
      {
        title: "Risk signals",
        text: "Four fixed-weight signals: a quote dated before the accident, a claimed amount far from the quote, a policy taken out very recently, a vague description. A missing document is never one.",
        file: "fraud.py",
      },
      {
        title: "Consistency between documents",
        text: "Is the incident type covered? Do the dates and amounts agree from one document to the next?",
        file: "consistency.py",
      },
    ],
  },
  {
    title: "The policy clauses",
    text: "Based on the facts noted, the system picks which of the five policy clauses apply (collision, mechanical failure exclusion, required documents, review on conflicts, deductible) and adds them to the notebook.",
    file: "contract/",
    engine: "rules",
  },
  {
    title: "The decision, made blind",
    text: "The decision-maker reads only the notebook. It proposes: covered, not covered or pending, the amount (quote minus deductible), the route, and an explanation in which every sentence cites a note or a clause.",
    file: "arbiter.py",
    engine: "rules+model",
    exit: "Error during the decision: the claim goes to a claims handler, never a made-up decision.",
  },
  {
    title: "Reference check",
    text: "Every reference cited must exist in the notebook. An unknown reference gets the decision rejected. If it came from the local model, it tries again, at most twice.",
    file: "contract/citations.py",
    engine: "rules",
    exit: "Still an unknown reference: state “citation_invalid”, the rejection stays visible and the claim goes to a claims handler.",
  },
  {
    title: "The route",
    text: "The claim takes one of three paths.",
    file: "arbiter.py",
    engine: "rules",
    branches: [
      { title: "Automatic", text: "A clear case: covered, or excluded by a specific clause." },
      { title: "Claims handler", text: "A missing document, an unreadable document or a rejected reference: a human decides." },
      { title: "Expert", text: "High risk signals: an expert checks. The system never concludes that there is fraud." },
    ],
  },
  {
    title: "The letter to the policyholder",
    text: "A draft written from the decision alone. The local model can write it; its letter is checked by rules (decision, amount, cited clauses, no accusation) and replaced by the fixed letter template if it fails.",
    file: "letter.py",
    engine: "rules+model",
  },
  {
    title: "What comes out",
    text: "Everything is kept and can be inspected.",
    file: "runs/, results/",
    engine: "rules",
    branches: [
      { title: "The decision", text: "As JSON, with its references and error states." },
      { title: "The trace", text: "Every step, its result and how long it took (runs/<claim>/trace.json)." },
      { title: "The letter", text: "The draft, to be checked by a claims handler before it is sent." },
      { title: "This site", text: "The claim as you see it, and the “Can you trust it?” page for the 4 test claims." },
    ],
  },
];

function EngineTag({ engine }: { engine: Engine }) {
  const tone =
    engine === "none"
      ? "border-wait text-wait"
      : engine === "rules+model"
        ? "border-ink bg-form text-ink"
        : "border-rule text-ink-soft";
  return (
    <span className={`inline-block rounded-full border px-2.5 py-0.5 text-sm ${tone}`}>
      {ENGINE_LABEL[engine]}
    </span>
  );
}

export default function PipelinePage() {
  return (
    <div className="flex flex-col gap-12">
      <header className="max-w-3xl">
        <h1 className="text-4xl font-bold leading-tight sm:text-5xl">
          How a claim travels, from arrival to the letter
        </h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Here, in order, is everything that happens to a claim. Every step is fixed-rule code;
          an AI model installed on the computer only reads the photos the rules cannot read,
          and two other steps can be handed to it, always under the same checks. The small file
          name points to the code, for anyone who wants to check.
        </p>
      </header>

      <ol className="relative flex flex-col gap-6 before:absolute before:bottom-6 before:left-[1.35rem] before:top-6 before:w-1 before:rounded before:bg-rule">
        {STAGES.map((stage, i) => (
          <li key={stage.title} className="relative grid grid-cols-[2.75rem_1fr] gap-x-4">
            <span
              aria-hidden="true"
              className={`relative z-10 flex h-11 w-11 items-center justify-center rounded-full text-lg font-bold ${
                stage.boundary ? "bg-marker text-ink ring-4 ring-paper" : "bg-ink text-white ring-4 ring-paper"
              }`}
            >
              {i + 1}
            </span>
            <div
              className={`rounded-lg border bg-white p-5 sm:p-6 ${
                stage.boundary ? "border-2 border-ink" : "border-rule"
              }`}
            >
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
                <h2 className="text-2xl font-bold leading-tight">
                  <span className="sr-only">Step {i + 1}: </span>
                  {stage.title}
                </h2>
                <EngineTag engine={stage.engine} />
              </div>
              <p className="mt-2 max-w-[70ch]">{stage.text}</p>
              <p className="mt-1 text-sm text-ink-soft">
                Code: <code>{stage.file}</code>
              </p>

              {stage.branches && (
                <ul
                  className={`mt-5 grid gap-3 ${
                    stage.branches.length >= 4
                      ? "sm:grid-cols-2 xl:grid-cols-4"
                      : stage.branches.length === 3
                        ? "md:grid-cols-3"
                        : "md:grid-cols-2"
                  }`}
                >
                  {stage.branches.map((b) => (
                    <li key={b.title} className="flex flex-col gap-1 rounded-md bg-paper p-4">
                      <span className="font-bold">{b.title}</span>
                      <span className="text-ink-soft">{b.text}</span>
                      {(b.file || (b.engine && b.engine !== stage.engine)) && (
                        <span className="mt-auto flex flex-wrap items-center gap-2 pt-2 text-sm text-ink-soft">
                          {b.file && <code>{b.file}</code>}
                          {b.engine && b.engine !== "rules" && <EngineTag engine={b.engine} />}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}

              {stage.exit && (
                <p className="mt-5 border-l-4 border-wait pl-4">
                  <span className="font-bold text-wait">If something goes wrong. </span>
                  {stage.exit}
                </p>
              )}
            </div>
          </li>
        ))}
      </ol>

      <section aria-labelledby="ai" className="max-w-3xl">
        <h2 id="ai" className="text-2xl font-bold">
          And the AI?
        </h2>
        <p className="mt-3">
          Rules first, model second. The drawings in the test claims are read by fixed rules,
          exact and instant. Only photos the rules cannot read go to an AI model installed on
          the computer, with no internet; its answer must name a known damage area, otherwise
          it is discarded. The decision and the letter are still written by fixed rules: a model
          can draft them if switched on, but on our test claims the rules do better. Everything a
          model produces goes through the same checks. Details on{" "}
          <Link href="/trust" className="font-bold underline underline-offset-4">
            Can you trust it?
          </Link>
        </p>
        <p className="mt-6">
          <Link href="/claims/CLM-SYN-003" className="font-bold underline underline-offset-4">
            See these steps on a real claim
          </Link>
          {" "}or{" "}
          <Link href="/submit" className="font-bold underline underline-offset-4">
            submit your own
          </Link>
          .
        </p>
      </section>
    </div>
  );
}
