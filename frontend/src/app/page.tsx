import Link from "next/link";
import { CaseFolder } from "@/components/CaseFolder";
import { LiveClaims } from "@/components/LiveClaims";
import { getAllCases, getCases, getInboxCases } from "@/lib/data";

const STEPS = [
  {
    title: "The claim arrives",
    text: "The claim form, the damage photos and the garage quote.",
  },
  {
    title: "Each document is read on its own",
    text: "The system notes what each document says, and exactly where it read it.",
  },
  {
    title: "A decision is made from these notes alone",
    text: "The decision-maker never sees the original files. Every sentence of its decision must cite a note or a policy clause; an unknown reference is rejected.",
  },
  {
    title: "A human takes over when needed",
    text: "A missing document or inconsistencies: the claim goes to a claims handler or an expert. The system never talks about fraud, only about points to check.",
  },
];

export default function HomePage() {
  const cases = getCases();
  const inbox = getInboxCases();
  const knownIds = getAllCases().map((c) => c.claimId);

  return (
    <div className="flex flex-col gap-20">
      <section aria-labelledby="title" className="max-w-3xl">
        <h1 id="title" className="text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl">
          A car insurance claim comes in. Here is how VeriClaim reviews it, and why it decides
          what it decides.
        </h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Four fictional claims have been run through the system. Open one to see what the
          policyholder sent, what the system noted, its decision and the letter drafted for the
          policyholder. No technical knowledge needed.
        </p>
      </section>

      <section aria-labelledby="claims">
        <h2 id="claims" className="sr-only">
          The four claims
        </h2>
        <ul className="grid gap-x-8 gap-y-10 md:grid-cols-2">
          {cases.map((c) => (
            <li key={c.claimId}>
              <CaseFolder c={c} />
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="new-claims" className="flex flex-col gap-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-[62ch]">
            <h2 id="new-claims" className="text-3xl font-bold">
              Try it with your own claim
            </h2>
            <p className="mt-2 text-ink-soft">
              Declare a fictional claim, attach photos or a quote, and watch the decision come in.
              Submitted claims appear here.
            </p>
          </div>
          <Link
            href="/submit"
            className="rounded-md bg-ink px-5 py-3 text-lg font-bold text-white hover:bg-ink/90"
          >
            Submit a claim
          </Link>
        </div>
        {inbox.length > 0 && (
          <ul className="grid gap-x-8 gap-y-10 md:grid-cols-2">
            {inbox.map((c) => (
              <li key={c.claimId}>
                <CaseFolder c={c} />
              </li>
            ))}
          </ul>
        )}
        <LiveClaims knownIds={knownIds} />
      </section>

      <section id="how-it-works" aria-labelledby="how-it-works-title" className="scroll-mt-8">
        <h2 id="how-it-works-title" className="text-3xl font-bold">
          How it works
        </h2>
        <ol className="mt-8 grid gap-8 md:grid-cols-4">
          {STEPS.map((step, i) => (
            <li key={step.title} className="border-t-4 border-ink pt-4">
              <span className="text-4xl font-bold text-ink-soft" aria-hidden="true">
                {i + 1}
              </span>
              <h3 className="mt-2 text-xl font-bold leading-snug">{step.title}</h3>
              <p className="mt-2 text-ink-soft">{step.text}</p>
            </li>
          ))}
        </ol>
        <p className="mt-10 max-w-[70ch]">
          To follow a claim step by step, from arrival to the letter, see{" "}
          <Link href="/how-it-works" className="font-bold underline underline-offset-4">
            the full pipeline
          </Link>
          . Everything runs on one computer, with no internet connection and no online AI
          service. To see how reliable the decisions are, and what has not been checked yet,
          read{" "}
          <Link href="/trust" className="font-bold underline underline-offset-4">
            Can you trust it?
          </Link>
        </p>
      </section>
    </div>
  );
}
