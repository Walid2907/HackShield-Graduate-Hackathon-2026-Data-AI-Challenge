import { CaseFolder } from "@/components/CaseFolder";
import { getCases } from "@/lib/data";

export default function ClaimsPage() {
  return (
    <div>
      <h1 className="text-4xl font-bold">Les dossiers</h1>
      <ul className="mt-10 grid gap-x-8 gap-y-10 md:grid-cols-2">
        {getCases().map((c) => (
          <li key={c.claimId}>
            <CaseFolder c={c} />
          </li>
        ))}
      </ul>
    </div>
  );
}
