import type { Metadata } from "next";
import { SubmitClaimForm } from "@/components/SubmitClaimForm";

export const metadata: Metadata = { title: "Submit a claim, VeriClaim" };

export default function SubmitPage() {
  return (
    <div className="flex flex-col gap-10">
      <header className="max-w-3xl">
        <h1 className="text-4xl font-bold leading-tight sm:text-5xl">Submit a claim</h1>
        <p className="mt-6 max-w-[62ch] text-lg text-ink-soft">
          Fill in the claim as a policyholder would, attach the documents, and the system reviews
          it straight away with exactly the same chain as the four demo claims. No idea where to
          start? The “Fill with an example” button prepares a complete claim you can edit.
        </p>
      </header>
      <SubmitClaimForm />
    </div>
  );
}
