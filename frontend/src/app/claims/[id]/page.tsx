import { notFound } from "next/navigation";
import { ClaimView } from "@/components/ClaimView";
import { getAllCases, getCase } from "@/lib/data";

export function generateStaticParams() {
  return getAllCases().map((c) => ({ id: c.claimId }));
}

export default async function ClaimPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const c = getCase(id);
  if (!c) notFound();
  return <ClaimView c={c} />;
}
