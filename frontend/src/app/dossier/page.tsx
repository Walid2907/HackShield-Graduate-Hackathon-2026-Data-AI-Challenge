import type { Metadata } from "next";
import { Suspense } from "react";
import { LiveClaim } from "@/components/LiveClaim";

export const metadata: Metadata = { title: "Dossier déposé, VeriClaim" };

// A claim submitted through the portal: not known when the site was built, so it is read
// live from the local API (/dossier?id=...).
export default function LiveClaimPage() {
  return (
    <Suspense fallback={<p>Chargement du dossier…</p>}>
      <LiveClaim />
    </Suspense>
  );
}
