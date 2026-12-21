"use client";

import { useRef, useState } from "react";
import {
  ProposalRequestError,
  withdrawProposal,
  type Proposal,
} from "@/lib/proposals";

/** Shared buyer action for the creation receipt and future proposal detail/list views. */
export function WithdrawProposalButton({
  proposal,
  onWithdrawn,
}: {
  proposal: Proposal;
  onWithdrawn: (proposal: Proposal) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const locked = useRef(false);
  if (proposal.status !== "pending") return null;

  async function withdraw() {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      onWithdrawn(await withdrawProposal(proposal.id));
    } catch (error) {
      setError(
        error instanceof ProposalRequestError
          ? error.message
          : "Could not withdraw the proposal. Please try again.",
      );
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="mt-5">
      <button
        type="button"
        onClick={withdraw}
        disabled={busy}
        className="inline-flex min-h-11 items-center rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted disabled:opacity-50"
      >
        {busy ? "Withdrawing…" : "Withdraw proposal"}
      </button>
      {error && (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
