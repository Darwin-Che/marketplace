"use client";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  createSellerProposalSubmitter,
  ProposalRequestError,
  type Proposal,
} from "@/lib/proposals";

export function SellerProposalActions({
  proposal,
  onChanged,
}: {
  proposal: Proposal;
  onChanged: (proposal: Proposal) => void;
}) {
  const router = useRouter();
  const submit = useRef(createSellerProposalSubmitter());
  const locked = useRef(false);
  const [busy, setBusy] = useState<"accept" | "reject" | null>(null);
  const [error, setError] = useState("");
  if (proposal.status !== "pending") return null;
  async function act(action: "accept" | "reject") {
    if (locked.current) return;
    locked.current = true;
    setBusy(action);
    setError("");
    try {
      onChanged(await submit.current(proposal.id, action));
      router.refresh();
    } catch (error) {
      setError(
        error instanceof ProposalRequestError
          ? error.message
          : "Could not save the action. Please retry.",
      );
      if (
        error instanceof ProposalRequestError &&
        [404, 409].includes(error.status)
      )
        router.refresh();
    } finally {
      locked.current = false;
      setBusy(null);
    }
  }
  return (
    <div className="mt-5">
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => act("accept")}
          className="min-h-11 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-50"
        >
          {busy === "accept" ? "Accepting…" : "Accept proposal"}
        </button>
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => act("reject")}
          className="min-h-11 rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted disabled:opacity-50"
        >
          {busy === "reject" ? "Rejecting…" : "Reject proposal"}
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
