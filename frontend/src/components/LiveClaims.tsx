"use client";

import { useEffect, useState } from "react";
import { CaseFolder } from "@/components/CaseFolder";
import { fetchClaims } from "@/lib/api";
import type { CaseData } from "@/types/case";

// Claims submitted since the site was built, read from the local API. Silent when the API
// is not running: the exported claims above are then the whole list.
export function LiveClaims({ knownIds }: { knownIds: string[] }) {
  const [claims, setClaims] = useState<CaseData[]>([]);

  useEffect(() => {
    fetchClaims()
      .then((all) => setClaims(all.filter((c) => !knownIds.includes(c.claimId))))
      .catch(() => setClaims([]));
  }, [knownIds]);

  if (claims.length === 0) return null;
  return (
    <ul className="grid gap-x-8 gap-y-10 md:grid-cols-2">
      {claims.map((c) => (
        <li key={c.claimId}>
          <CaseFolder c={c} href={`/dossier?id=${encodeURIComponent(c.claimId)}`} />
        </li>
      ))}
    </ul>
  );
}
