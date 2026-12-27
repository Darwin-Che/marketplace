"use client";

import { useState } from "react";
import { ProposalItem } from "@/components/proposals/proposal-item";
import { ProposalListingSummary } from "@/components/proposals/proposal-listing-summary";
import type { ProposalGroup, ProposalSide } from "@/lib/proposal-groups-client";
import type { Proposal } from "@/lib/proposals";

/** One listing with the viewer's proposals on it, or everyone's for its seller. */
export function ProposalGroupCard({
  group: { listing, proposals },
  side,
  loadedAt,
}: {
  group: ProposalGroup;
  side: ProposalSide;
  loadedAt: number;
}) {
  // Show a withdrawal at once, over what the server sent with the page.
  const [withdrawn, setWithdrawn] = useState<Record<string, Proposal>>({});
  const headingId = `proposals-${listing.id}`;

  return (
    <section
      aria-labelledby={headingId}
      className="rounded-2xl border border-border bg-secondary/40 p-3 sm:p-4"
    >
      <ProposalListingSummary
        listing={listing}
        side={side}
        headingId={headingId}
        note={`${proposals.length} ${proposals.length === 1 ? "proposal" : "proposals"}`}
      />
      <ul className="mt-3 grid gap-3">
        {proposals.map((proposal) => (
          <ProposalItem
            key={proposal.id}
            proposal={{ ...proposal, ...withdrawn[proposal.id] }}
            viewer={side}
            loadedAt={loadedAt}
            onWithdrawn={(updated) =>
              setWithdrawn((current) => ({ ...current, [updated.id]: updated }))
            }
          />
        ))}
      </ul>
    </section>
  );
}
