"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiOfflineNotice } from "@/components/ApiOfflineNotice";
import { ApiOffline, fetchPolicies, submitClaim, toBase64, type PolicyOption } from "@/lib/api";
import { COVERAGE, INCIDENT_TYPE, formatEuro } from "@/lib/labels";

const ACCEPT = ".svg,.png,.jpg,.jpeg,.txt,.pdf,.wav,.mp3";
const TYPES = ["collision", "mechanical_failure", "theft", "glass"] as const;

// Same drawings and quote as demonstration file 1, served by the site itself.
const EXAMPLE = {
  incidentDate: "2026-11-17",
  incidentType: "collision",
  description: "Side impact while parking in a car park.",
  amount: "1850",
  files: ["/pieces/CLM-SYN-001/damage-left-side.svg", "/pieces/CLM-SYN-001/repair-estimate.txt"],
};

function describePolicy(p: PolicyOption): string {
  const cover = p.coverage.map((k) => COVERAGE[k] ?? k).join(", ");
  return `${p.policyId}: covers ${cover}, deductible ${formatEuro(p.deductibleEur)}`;
}

function kindOf(name: string): string {
  const ext = name.toLowerCase().split(".").pop() ?? "";
  if (["svg", "png", "jpg", "jpeg"].includes(ext)) return "Photo";
  if (["txt", "pdf"].includes(ext)) return "Quote or document";
  if (["wav", "mp3"].includes(ext)) return "Voice recording";
  return "File";
}

export function SubmitClaimForm() {
  const router = useRouter();
  const [policies, setPolicies] = useState<PolicyOption[] | null>(null);
  const [offline, setOffline] = useState(false);
  const [policyId, setPolicyId] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [incidentType, setIncidentType] = useState("collision");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetchPolicies()
      .then((list) => {
        setPolicies(list);
        setPolicyId((current) => current || list[0]?.policyId || "");
      })
      .catch((e) => setOffline(e instanceof ApiOffline));
  }, []);

  async function fillExample() {
    setError(null);
    setIncidentDate(EXAMPLE.incidentDate);
    setIncidentType(EXAMPLE.incidentType);
    setDescription(EXAMPLE.description);
    setAmount(EXAMPLE.amount);
    if (policies?.length) setPolicyId(policies[0].policyId);
    const loaded = await Promise.all(
      EXAMPLE.files.map(async (url) => {
        const blob = await (await fetch(url)).blob();
        return new File([blob], url.split("/").pop() ?? "piece", { type: blob.type });
      }),
    );
    setFiles(loaded);
  }

  function addFiles(list: FileList | null) {
    if (!list) return;
    setFiles((current) => [...current, ...Array.from(list)]);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const attachments = await Promise.all(
        files.map(async (f) => ({ name: f.name, contentBase64: await toBase64(f) })),
      );
      const result = await submitClaim({
        incidentDate,
        incidentType,
        description,
        declaredAmountEur: amount === "" ? null : Number(amount),
        policyId,
        attachments,
      });
      router.push(`/claim?id=${encodeURIComponent(result.claimId)}`);
    } catch (e) {
      if (e instanceof ApiOffline) setOffline(true);
      setError(e instanceof Error ? e.message : "Sending failed.");
      setBusy(false);
    }
  }

  const label = "block font-bold";
  const field =
    "mt-1 w-full rounded-md border border-rule bg-white px-3 py-2 text-base focus-visible:outline-ink";

  return (
    <div className="flex flex-col gap-8">
      {offline && <ApiOfflineNotice what="To submit and analyse a claim," />}

      <form onSubmit={onSubmit} className="grid gap-8 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <fieldset className="flex flex-col gap-5 rounded-lg bg-form p-6" disabled={busy}>
          <legend className="sr-only">Policyholder declaration</legend>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-bold">The declaration</h2>
            <button
              type="button"
              onClick={fillExample}
              className="rounded-md border-2 border-ink bg-white px-3 py-1.5 font-bold hover:bg-paper"
            >
              Fill with an example
            </button>
          </div>

          <div>
            <label htmlFor="policy" className={label}>
              Policyholder&apos;s policy
            </label>
            <select
              id="policy"
              required
              value={policyId}
              onChange={(e) => setPolicyId(e.target.value)}
              className={field}
            >
              {!policies && <option value="">Policies unavailable</option>}
              {policies?.map((p) => (
                <option key={p.policyId} value={p.policyId}>
                  {describePolicy(p)}
                </option>
              ))}
            </select>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <label htmlFor="date" className={label}>
                Incident date
              </label>
              <input
                id="date"
                type="date"
                required
                value={incidentDate}
                onChange={(e) => setIncidentDate(e.target.value)}
                className={field}
              />
            </div>
            <div>
              <label htmlFor="amount" className={label}>
                Amount claimed (€)
              </label>
              <input
                id="amount"
                type="number"
                min={0}
                step={1}
                inputMode="numeric"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className={field}
              />
            </div>
          </div>

          <fieldset>
            <legend className={label}>Incident type</legend>
            <div className="mt-2 flex flex-wrap gap-x-6 gap-y-2">
              {TYPES.map((t) => (
                <label key={t} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="type"
                    value={t}
                    checked={incidentType === t}
                    onChange={() => setIncidentType(t)}
                    className="h-4 w-4 accent-ink"
                  />
                  {INCIDENT_TYPE[t]}
                </label>
              ))}
            </div>
          </fieldset>

          <div>
            <label htmlFor="description" className={label}>
              What happened
            </label>
            <textarea
              id="description"
              rows={3}
              maxLength={2000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className={field}
            />
          </div>
        </fieldset>

        <div className="flex flex-col gap-5">
          <fieldset className="rounded-lg border border-rule bg-white p-6" disabled={busy}>
            <legend className="sr-only">Attachments</legend>
            <h2 className="text-xl font-bold">Attachments</h2>
            <p className="mt-1 text-ink-soft">
              Damage photos (SVG, JPG, PNG), garage quote (text or PDF), voice recording (MP3,
              WAV).
            </p>
            <label
              htmlFor="files"
              className="mt-4 flex cursor-pointer items-center justify-center rounded-md border-2 border-dashed border-ink-soft p-5 text-center font-bold hover:bg-paper"
            >
              Choose files
            </label>
            <input
              id="files"
              ref={fileInput}
              type="file"
              multiple
              accept={ACCEPT}
              onChange={(e) => addFiles(e.target.files)}
              className="sr-only"
            />
            {files.length === 0 ? (
              <p className="mt-3 text-ink-soft">No documents yet.</p>
            ) : (
              <ul className="mt-3 divide-y divide-rule/70">
                {files.map((f, i) => (
                  <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-3 py-2">
                    <span>
                      <span className="font-bold">{kindOf(f.name)}</span>
                      <span className="block text-sm text-ink-soft">{f.name}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setFiles((cur) => cur.filter((_, j) => j !== i))}
                      className="text-sm font-bold underline underline-offset-4"
                      aria-label={`Remove ${f.name}`}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-sm text-ink-soft">
              Drawings are read instantly by fixed rules. Real photos (JPG, PNG) go to the vision
              model installed on this computer, about 25 seconds each. If it is not running, they
              are flagged as unread, like scanned PDFs, and the claim goes to a claims handler,
              without anything being made up.
            </p>
          </fieldset>

          <p className="rounded-lg bg-white p-4 text-sm">
            <span className="font-bold">Fictional data only. </span>
            The claim is saved on this computer (folder <code>data/inbox</code>) and is not sent
            anywhere else.
          </p>

          {error && !offline && (
            <p role="alert" className="rounded-lg border-2 border-no bg-white p-4 font-bold text-no">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={busy || offline || !policies}
            className="rounded-md bg-ink px-5 py-3 text-lg font-bold text-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Analysing…" : "Analyse the claim"}
          </button>
        </div>
      </form>
    </div>
  );
}
