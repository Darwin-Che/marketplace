"use client";

import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { UserAvatar } from "@/components/auth/user-avatar";
import { ProposalListingSummary } from "@/components/proposals/proposal-listing-summary";
import { ProposalStatusBadge } from "@/components/proposals/proposal-status-badge";
import { SellerProposalActions } from "@/components/proposals/seller-proposal-actions";
import { WithdrawProposalButton } from "@/components/proposals/withdraw-proposal-button";
import {
  proposalHistory,
  type ProposalDetail,
} from "@/lib/proposal-detail-client";
import { formatOffer, type Proposal } from "@/lib/proposals";

const cardClass = "rounded-xl border border-border bg-card p-4 sm:p-5";

const HISTORY_LABELS: Record<Proposal["status"], string> = {
  pending: "Proposal sent",
  accepted: "Accepted by the seller",
  rejected: "Rejected by the seller",
  withdrawn: "Withdrawn by the buyer",
  outofstock: "Out of stock",
};

/** The viewer's own time zone, once the browser takes over from the server. */
function LocalTime({ dateTime }: { dateTime: string }) {
  const inBrowser = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );
  const text = new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: inBrowser ? undefined : "UTC",
  }).format(new Date(dateTime));
  return <time dateTime={dateTime}>{text}</time>;
}

export function ProposalDetailView({ initial }: { initial: ProposalDetail }) {
  // Keep the completed action locally while refreshing server data.
  const [withdrawn, setWithdrawn] = useState<Proposal | null>(null);
  const proposal = { ...initial, ...withdrawn };
  const { listing, viewer } = proposal;
  const person = viewer === "seller" ? proposal.buyer : proposal.seller;

  return (
    <div className="grid gap-4">
      <section aria-labelledby="proposal-listing" className={cardClass}>
        <ProposalListingSummary
          listing={listing}
          side={viewer}
          headingId="proposal-listing"
        />
      </section>

      <section aria-labelledby="proposal-offer" className={cardClass}>
        <h2 id="proposal-offer" className="sr-only">
          Offer
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-2xl font-bold">
            {formatOffer(proposal.total_price)}
          </p>
          <ProposalStatusBadge status={proposal.status} />
        </div>
        <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-muted-foreground">Quantity</dt>
            <dd className="mt-1 font-medium">{proposal.quantity}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Logistics</dt>
            <dd className="mt-1 font-medium capitalize">
              {proposal.logistic_method}
            </dd>
          </div>
          {proposal.comment && (
            <div className="sm:col-span-2">
              <dt className="text-muted-foreground">Comment</dt>
              <dd className="mt-1 whitespace-pre-wrap [overflow-wrap:anywhere]">
                {proposal.comment}
              </dd>
            </div>
          )}
        </dl>
        {viewer === "seller" && (
          <SellerProposalActions proposal={proposal} onChanged={setWithdrawn} />
        )}
        {viewer === "buyer" && (
          <WithdrawProposalButton
            proposal={proposal}
            onWithdrawn={setWithdrawn}
          />
        )}
      </section>

      <Link
        href={`/users/${encodeURIComponent(person.id)}`}
        className={`${cardClass} flex items-center gap-3 transition-colors hover:border-ring/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring`}
      >
        <UserAvatar user={person} size={44} />
        <span className="min-w-0">
          <span className="block text-xs text-muted-foreground">
            {viewer === "seller" ? "Buyer" : "Seller"}
          </span>
          <span className="block truncate font-semibold">{person.name}</span>
        </span>
      </Link>

      <section aria-labelledby="proposal-history" className={cardClass}>
        <h2 id="proposal-history" className="font-semibold">
          History
        </h2>
        <ol className="mt-3 grid gap-3 text-sm">
          {proposalHistory(proposal).map(({ status, at }) => (
            <li
              key={status}
              className="flex flex-wrap justify-between gap-x-4 gap-y-1"
            >
              <span className="font-medium">{HISTORY_LABELS[status]}</span>
              <span className="text-muted-foreground">
                <LocalTime dateTime={at} />
              </span>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
