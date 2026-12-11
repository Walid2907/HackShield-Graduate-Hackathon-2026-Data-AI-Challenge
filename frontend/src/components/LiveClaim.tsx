"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiOfflineNotice } from "@/components/ApiOfflineNotice";
import { ClaimView } from "@/components/ClaimView";
import { ApiOffline, fetchClaim } from "@/lib/api";
import type { CaseData } from "@/types/case";

type State =
  | { kind: "loading" }
  | { kind: "offline" }
  | { kind: "error"; message: string }
  | { kind: "ready"; claim: CaseData };

export function LiveClaim() {
  const id = useSearchParams().get("id") ?? "";
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    if (!id) return;
    fetchClaim(id)
      .then((claim) => setState({ kind: "ready", claim }))
      .catch((e) =>
        setState(
          e instanceof ApiOffline
            ? { kind: "offline" }
            : { kind: "error", message: e instanceof Error ? e.message : "Erreur" },
        ),
      );
  }, [id]);

  if (!id || state.kind === "error") {
    return (
      <div className="max-w-3xl">
        <h1 className="text-3xl font-bold">Claim not found</h1>
        <p className="mt-3">
          This link does not match any claim. Find them all on the{" "}
          <Link href="/" className="font-bold underline underline-offset-4">
            home page
          </Link>
          .
        </p>
      </div>
    );
  }
  if (state.kind === "offline") return <ApiOfflineNotice what="To show a submitted claim," />;
  if (state.kind === "loading") return <p>Loading the claim…</p>;
  return <ClaimView c={state.claim} />;
}
