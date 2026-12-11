import type { Metadata } from "next";
import { Suspense } from "react";
import { LiveClaim } from "@/components/LiveClaim";

export const metadata: Metadata = { title: "Submitted claim, VeriClaim" };

// A claim submitted through the portal: not known when the site was built, so it is read
// live from the local API (/claim?id=...).
export default function LiveClaimPage() {
  return (
    <Suspense fallback={<p>Loading the claim…</p>}>
      <LiveClaim />
    </Suspense>
  );
}
