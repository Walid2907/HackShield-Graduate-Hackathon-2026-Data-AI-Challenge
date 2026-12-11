import Link from "next/link";
import { Stamp } from "@/components/Stamp";
import { ATTACHMENT_LABEL, caseNumber, formatEuro, storyOf, verdictOf } from "@/lib/labels";
import type { CaseData } from "@/types/case";

// One claim as a paper file folder: a tab with its number, the story, what was sent, and
// the outcome stamp. The whole folder is the link.
export function CaseFolder({ c, href }: { c: CaseData; href?: string }) {
  const story = storyOf(c);
  const verdict = verdictOf(c.decision, c.route);
  const sent = ["Formulaire", ...(c.input?.attachments ?? []).map((a) => ATTACHMENT_LABEL[a.kind] ?? a.name)];

  return (
    <Link
      href={href ?? `/claims/${c.claimId}`}
      className="group block focus-visible:outline-offset-4"
      aria-label={`Dossier ${caseNumber(c.claimId)} : ${story.title}. Résultat : ${verdict.stamp}. Ouvrir le dossier.`}
    >
      <div className="ml-4 inline-block rounded-t-lg border border-b-0 border-rule bg-form px-4 py-1 text-sm font-bold">
        {c.claimId.startsWith("CLM-SYN-") ? `Dossier ${caseNumber(c.claimId)}` : "Nouveau dossier"}
      </div>
      <article className="relative flex h-full min-h-60 flex-col rounded-lg rounded-tl-none border border-rule bg-white p-6 transition-colors group-hover:border-ink">
        <h3 className="max-w-[22ch] text-2xl font-bold leading-tight">{story.title}</h3>
        <p className="mt-3 text-ink-soft">Pièces envoyées : {sent.join(", ").toLowerCase().replace(/^./, (m) => m.toUpperCase())}</p>
        <div className="mt-auto flex flex-wrap items-end justify-between gap-4 pt-6">
          <Stamp text={verdict.stamp} tone={verdict.tone} />
          <span className="text-right">
            {c.eligibleAmountEur !== null && (
              <span className="block text-xl font-bold">{formatEuro(c.eligibleAmountEur)}</span>
            )}
            <span className="font-bold underline underline-offset-4 group-hover:decoration-2">
              Ouvrir le dossier
            </span>
          </span>
        </div>
      </article>
    </Link>
  );
}
