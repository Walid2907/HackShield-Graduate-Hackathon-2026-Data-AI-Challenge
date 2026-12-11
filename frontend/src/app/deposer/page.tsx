import type { Metadata } from "next";
import { SubmitClaimForm } from "@/components/SubmitClaimForm";

export const metadata: Metadata = { title: "Déposer un dossier, VeriClaim" };

export default function SubmitPage() {
  return (
    <div className="flex flex-col gap-10">
      <header className="max-w-3xl">
        <h1 className="text-4xl font-bold leading-tight sm:text-5xl">Déposer un dossier</h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Remplissez la déclaration comme le ferait un assuré, joignez les pièces, et le système
          l&apos;examine aussitôt avec exactement la même chaîne que les quatre dossiers de
          démonstration. Pas d&apos;idée ? Le bouton « Remplir avec un exemple » prépare un
          dossier complet que vous pouvez modifier.
        </p>
      </header>
      <SubmitClaimForm />
    </div>
  );
}
