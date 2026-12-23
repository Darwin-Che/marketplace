"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { ProposalItem } from "@/components/proposals/proposal-item";
import type { ListingStatus } from "@/lib/api";
import type {
  ProposalGroup,
  ProposalListing,
  ProposalSide,
} from "@/lib/proposal-groups-client";
import type { Proposal } from "@/lib/proposals";

const UNAVAILABLE_LABELS: Partial<Record<ListingStatus, string>> = {
  hidden: "No longer listed",
  sold: "Sold",
  archived: "No longer listed",
};

/** Listings off the market open only for their seller, on the edit page. */
function listingHref(listing: ProposalListing, side: ProposalSide) {
  const href = `/listings/${encodeURIComponent(listing.id)}`;
  if (listing.status === "available") return href;
  return side === "seller" ? `${href}/edit` : null;
}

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
  const href = listingHref(listing, side);
  const headingId = `proposals-${listing.id}`;
  const unavailable = UNAVAILABLE_LABELS[listing.status];

  return (
    <section
      aria-labelledby={headingId}
      className="rounded-2xl border border-border bg-secondary/40 p-3 sm:p-4"
    >
      <div className="flex items-center gap-3">
        <div className="relative size-14 shrink-0 overflow-hidden rounded-lg bg-secondary">
          {listing.cover_image && (
            <Image
              src={listing.cover_image}
              alt=""
              fill
              sizes="56px"
              unoptimized
              className="object-cover"
            />
          )}
        </div>
        <div className="min-w-0">
          <h2
            id={headingId}
            className="font-bold leading-snug [overflow-wrap:anywhere]"
          >
            {href ? (
              <Link
                href={href}
                className="rounded-sm hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                {listing.title}
              </Link>
            ) : (
              listing.title
            )}
          </h2>
          <p className="mt-0.5 text-sm text-muted-foreground">
            {[
              side === "buyer" && `Seller: ${listing.publisher.name}`,
              unavailable,
              `${proposals.length} ${proposals.length === 1 ? "proposal" : "proposals"}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      </div>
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
