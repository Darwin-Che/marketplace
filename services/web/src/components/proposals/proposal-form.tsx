"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";
import type { Listing } from "@/lib/api";
import { useCurrentUser, goToSignIn } from "@/lib/auth/use-current-user";
import {
  createProposalSubmitter,
  prepareProposal,
  proposalDraft,
  ProposalRequestError,
  type Proposal,
  type ProposalErrors,
} from "@/lib/proposals";
import { WithdrawProposalButton } from "./withdraw-proposal-button";

const inputClass =
  "mt-2 min-h-11 w-full rounded-lg border border-input bg-background px-3 py-2 outline-none focus:border-ring";

export function ProposalForm({ listing }: { listing: Listing }) {
  const state = useCurrentUser();
  const [draft, setDraft] = useState(() => proposalDraft(listing));
  const [errors, setErrors] = useState<ProposalErrors>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const locked = useRef(false);
  const submitter = useRef<ReturnType<typeof createProposalSubmitter> | null>(
    null,
  );
  const receipt = useRef<HTMLDivElement>(null);

  if (state.status === "loading")
    return <p role="status">Checking your account…</p>;
  if (state.status === "guest")
    return (
      <div className="rounded-xl border border-border p-6">
        <p>Sign in to make a proposal on this item.</p>
        <button
          type="button"
          onClick={goToSignIn}
          className="mt-4 min-h-11 rounded-lg bg-primary px-5 font-semibold text-primary-foreground"
        >
          Sign in
        </button>
      </div>
    );
  if (state.user.id === listing.publisher.id)
    return <p role="status">You cannot make a proposal on your own listing.</p>;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (locked.current) return;
    const result = prepareProposal(draft, listing);
    setErrors(result.errors ?? {});
    setError("");
    if (!result.data) return;
    locked.current = true;
    setBusy(true);
    try {
      submitter.current ??= createProposalSubmitter();
      const created = await submitter.current(result.data);
      setProposal(created);
      requestAnimationFrame(() => receipt.current?.focus());
    } catch (error) {
      if (error instanceof ProposalRequestError) {
        setErrors(error.fields);
        setError(error.message);
      } else
        setError(
          "Your proposal could not be confirmed. Retry with the same details to avoid creating a duplicate.",
        );
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }

  function fieldError(field: keyof ProposalErrors) {
    return errors[field] ? (
      <p
        id={`proposal-${field}-error`}
        className="mt-1 text-sm text-destructive"
      >
        {errors[field]}
      </p>
    ) : null;
  }

  if (proposal)
    return (
      <div
        ref={receipt}
        tabIndex={-1}
        className="rounded-xl border border-primary/30 bg-card p-6 outline-none"
      >
        <h2 role="status" className="text-xl font-semibold">
          {proposal.status === "withdrawn"
            ? "Proposal withdrawn"
            : "Proposal submitted"}
        </h2>
        <p className="mt-2 text-sm text-muted-foreground">
          {proposal.status === "pending"
            ? "Waiting for the seller. Stock is confirmed when the seller accepts."
            : "The seller can no longer accept this proposal."}
        </p>
        <dl className="mt-5 space-y-3 text-sm">
          <div>
            <dt className="font-semibold">Item</dt>
            <dd>{listing.title}</dd>
          </div>
          <div>
            <dt className="font-semibold">Quantity</dt>
            <dd>{proposal.quantity}</dd>
          </div>
          <div>
            <dt className="font-semibold">Total offer</dt>
            <dd>${proposal.total_price}</dd>
          </div>
          <div>
            <dt className="font-semibold">Logistics</dt>
            <dd className="capitalize">{proposal.logistic_method}</dd>
          </div>
          {proposal.comment && (
            <div>
              <dt className="font-semibold">Comment</dt>
              <dd className="whitespace-pre-wrap break-words">
                {proposal.comment}
              </dd>
            </div>
          )}
          <div>
            <dt className="font-semibold">Proposal ID</dt>
            <dd className="break-all">{proposal.id}</dd>
          </div>
        </dl>
        <WithdrawProposalButton proposal={proposal} onWithdrawn={setProposal} />
        <Link
          href={`/listings/${encodeURIComponent(listing.id)}`}
          className="mt-5 inline-flex min-h-11 items-center text-sm font-semibold text-primary underline"
        >
          Back to item
        </Link>
      </div>
    );

  return (
    <form
      onSubmit={submit}
      noValidate
      className="rounded-xl border border-border bg-card p-6"
    >
      <fieldset disabled={busy} className="space-y-5 disabled:opacity-60">
        <legend className="sr-only">Proposal details</legend>
        <p className="text-sm text-muted-foreground">
          Offers are final once submitted. You can withdraw a pending offer and
          create a new one.
        </p>
        <div>
          <label htmlFor="proposal-quantity" className="font-medium">
            Quantity
          </label>
          <input
            id="proposal-quantity"
            type="number"
            min="1"
            max={listing.quantity}
            step="1"
            value={draft.quantity}
            onChange={(event) =>
              setDraft({ ...draft, quantity: event.target.value })
            }
            aria-invalid={!!errors.quantity}
            aria-describedby={
              errors.quantity ? "proposal-quantity-error" : undefined
            }
            className={inputClass}
          />
          {fieldError("quantity")}
          <p className="mt-1 text-xs text-muted-foreground">
            {listing.quantity} currently available
          </p>
        </div>
        <div>
          <label htmlFor="proposal-total-price" className="font-medium">
            Total offer (USD)
          </label>
          <input
            id="proposal-total-price"
            type="text"
            inputMode="decimal"
            value={draft.total_price}
            onChange={(event) =>
              setDraft({ ...draft, total_price: event.target.value })
            }
            aria-invalid={!!errors.total_price}
            aria-describedby={
              errors.total_price ? "proposal-total_price-error" : undefined
            }
            className={inputClass}
          />
          {fieldError("total_price")}
          <p className="mt-1 text-xs text-muted-foreground">
            Total for all requested items, rather than price per item.
          </p>
        </div>
        <div>
          <label htmlFor="proposal-logistics" className="font-medium">
            Logistics
          </label>
          <select
            id="proposal-logistics"
            value={draft.logistic_method}
            onChange={(event) =>
              setDraft({ ...draft, logistic_method: event.target.value })
            }
            aria-invalid={!!errors.logistic_method}
            aria-describedby={
              errors.logistic_method
                ? "proposal-logistic_method-error"
                : undefined
            }
            className={inputClass}
          >
            <option value="">Choose a method</option>
            {listing.logistics.map(({ method }) => (
              <option key={method} value={method}>
                {method[0].toUpperCase() + method.slice(1)}
              </option>
            ))}
          </select>
          {fieldError("logistic_method")}
        </div>
        <div>
          <label htmlFor="proposal-comment" className="font-medium">
            Comment (optional)
          </label>
          <textarea
            id="proposal-comment"
            rows={4}
            value={draft.comment}
            onChange={(event) =>
              setDraft({ ...draft, comment: event.target.value })
            }
            aria-invalid={!!errors.comment}
            aria-describedby={
              errors.comment ? "proposal-comment-error" : undefined
            }
            className={inputClass}
          />
          {fieldError("comment")}
        </div>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy || !listing.logistics.length}
          className="min-h-11 rounded-lg bg-primary px-5 font-semibold text-primary-foreground disabled:opacity-50"
        >
          {busy ? "Submitting…" : "Submit proposal"}
        </button>
        {!listing.logistics.length && (
          <p role="status" className="text-sm text-muted-foreground">
            This seller has not added a logistics method, so this item cannot
            receive proposals yet.
          </p>
        )}
      </fieldset>
    </form>
  );
}
