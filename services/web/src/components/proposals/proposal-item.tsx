"use client";

import Link from "next/link";
import { UserAvatar } from "@/components/auth/user-avatar";
import { RelativeTimeClient } from "@/components/marketplace/relative-time-client";
import { WithdrawProposalButton } from "@/components/proposals/withdraw-proposal-button";
import {
  PROPOSAL_STATUS_LABELS,
  type Proposal,
  type ProposalWithBuyer,
} from "@/lib/proposals";
import { cn } from "@/lib/utils";

const STATUS_CLASSES: Record<Proposal["status"], string> = {
  pending: "bg-secondary text-secondary-foreground",
  accepted: "bg-primary text-primary-foreground",
  rejected: "bg-destructive/10 text-destructive",
  withdrawn: "bg-muted text-muted-foreground",
  outofstock: "bg-muted text-muted-foreground",
};

const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

/** One offer in a list. Sellers see who made it; buyers can withdraw it. */
export function ProposalItem({
  proposal,
  viewer,
  loadedAt,
  onWithdrawn,
}: {
  proposal: ProposalWithBuyer;
  viewer: "buyer" | "seller";
  loadedAt: number;
  onWithdrawn: (proposal: Proposal) => void;
}) {
  const { buyer } = proposal;
  return (
    <li className="rounded-xl border border-border bg-card p-4">
      {viewer === "seller" && (
        <Link
          href={`/users/${encodeURIComponent(buyer.id)}`}
          className="mb-3 inline-flex min-h-11 max-w-full items-center gap-2 rounded-lg font-semibold hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          <UserAvatar user={buyer} size={32} />
          <span className="truncate">{buyer.name}</span>
        </Link>
      )}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <p className="text-lg font-bold">
          {money.format(Number(proposal.total_price))}
        </p>
        <span
          className={cn(
            "rounded-full px-2.5 py-0.5 text-xs font-medium",
            STATUS_CLASSES[proposal.status],
          )}
        >
          {PROPOSAL_STATUS_LABELS[proposal.status]}
        </span>
        <span className="ml-auto text-xs text-muted-foreground">
          <RelativeTimeClient
            dateTime={proposal.updated_at}
            initialNow={loadedAt}
          />
        </span>
      </div>
      <p className="mt-1 text-sm text-muted-foreground">
        Quantity {proposal.quantity} ·{" "}
        <span className="capitalize">{proposal.logistic_method}</span>
      </p>
      {proposal.comment && (
        <p className="mt-3 text-sm whitespace-pre-wrap [overflow-wrap:anywhere]">
          {proposal.comment}
        </p>
      )}
      {viewer === "buyer" && (
        <WithdrawProposalButton proposal={proposal} onWithdrawn={onWithdrawn} />
      )}
    </li>
  );
}
