import Link from "next/link";
import { CaseFolder } from "@/components/CaseFolder";
import { LiveClaims } from "@/components/LiveClaims";
import { getAllCases, getCases, getInboxCases } from "@/lib/data";

const STEPS = [
  {
    title: "Le dossier arrive",
    text: "Le formulaire de déclaration, les photos des dégâts et le devis du garage.",
  },
  {
    title: "Chaque pièce est lue séparément",
    text: "Le système note ce que dit chaque pièce, avec l'endroit exact où il l'a lu.",
  },
  {
    title: "Une décision est prise sur ces seules notes",
    text: "Le décideur ne voit jamais les fichiers d'origine. Chaque phrase de sa décision doit citer une note ou un article du contrat ; une référence inconnue est rejetée.",
  },
  {
    title: "Un humain reprend la main si besoin",
    text: "Pièce manquante ou incohérences : le dossier part chez un gestionnaire ou un expert. Le système ne parle jamais de fraude, seulement de points à vérifier.",
  },
];

export default function HomePage() {
  const cases = getCases();
  const inbox = getInboxCases();
  const knownIds = getAllCases().map((c) => c.claimId);

  return (
    <div className="flex flex-col gap-20">
      <section aria-labelledby="titre" className="max-w-3xl">
        <h1 id="titre" className="text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl">
          Un sinistre auto est déclaré. Voici comment VeriClaim l&apos;examine, et pourquoi il
          décide ce qu&apos;il décide.
        </h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Quatre dossiers fictifs ont été passés dans le système. Ouvrez-en un : vous verrez ce
          que l&apos;assuré a envoyé, ce que le système en a retenu, sa décision et la lettre
          préparée pour l&apos;assuré. Aucune connaissance technique n&apos;est nécessaire.
        </p>
      </section>

      <section aria-labelledby="dossiers">
        <h2 id="dossiers" className="sr-only">
          Les quatre dossiers
        </h2>
        <ul className="grid gap-x-8 gap-y-10 md:grid-cols-2">
          {cases.map((c) => (
            <li key={c.claimId}>
              <CaseFolder c={c} />
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="nouveaux" className="flex flex-col gap-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-[62ch]">
            <h2 id="nouveaux" className="text-3xl font-bold">
              Essayez avec votre propre dossier
            </h2>
            <p className="mt-2 text-ink-soft">
              Déclarez un sinistre fictif, joignez des photos ou un devis, et voyez la décision
              arriver. Les dossiers déposés s&apos;affichent ici.
            </p>
          </div>
          <Link
            href="/deposer"
            className="rounded-md bg-ink px-5 py-3 text-lg font-bold text-white hover:bg-ink/90"
          >
            Déposer un dossier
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

      <section id="fonctionnement" aria-labelledby="fonctionnement-titre" className="scroll-mt-8">
        <h2 id="fonctionnement-titre" className="text-3xl font-bold">
          Comment ça marche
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
          Pour suivre un dossier pas à pas, de son arrivée à la lettre, voyez{" "}
          <Link href="/fonctionnement" className="font-bold underline underline-offset-4">
            le parcours complet
          </Link>
          . Tout fonctionne sur un ordinateur, sans connexion internet et sans service
          d&apos;intelligence artificielle en ligne. Pour savoir à quel point les décisions sont
          fiables, et ce qui n&apos;a pas encore été vérifié, lisez{" "}
          <Link href="/confiance" className="font-bold underline underline-offset-4">
            Peut-on s&apos;y fier ?
          </Link>
        </p>
      </section>
    </div>
  );
}
