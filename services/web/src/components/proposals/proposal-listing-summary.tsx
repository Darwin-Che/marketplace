import Image from "next/image";
import Link from "next/link";
import type { ListingStatus } from "@/lib/api";
import type {
  ProposalListing,
  ProposalSide,
} from "@/lib/proposal-groups-client";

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

/** The listing that proposals are about, with a link when the viewer can open it. */
export function ProposalListingSummary({
  listing,
  side,
  headingId,
  note,
}: {
  listing: ProposalListing;
  side: ProposalSide;
  headingId: string;
  note?: string;
}) {
  const href = listingHref(listing, side);
  const unavailable = UNAVAILABLE_LABELS[listing.status];
  return (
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
            note,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
    </div>
  );
}
