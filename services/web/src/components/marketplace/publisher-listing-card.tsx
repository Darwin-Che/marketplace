import Link from "next/link";
import { Pencil } from "lucide-react";
import { ListingCard } from "@/components/marketplace/listing-card";
import { buttonVariants } from "@/components/ui/button";
import type { Listing, ListingStatus } from "@/lib/api";

const statusLabels: Record<ListingStatus, string> = {
  available: "Available",
  hidden: "Hidden",
  sold: "Sold",
  archived: "Archived",
};

export function PublisherListingCard({ listing }: { listing: Listing }) {
  return (
    <div className="rounded-xl shadow-[0_2px_8px_#20252204]">
      <ListingCard listing={listing} className="rounded-b-none shadow-none" />
      <div className="flex items-center justify-between gap-3 rounded-b-xl border border-t-0 border-border bg-secondary/40 px-3 py-2 sm:px-4">
        <p className="text-sm font-medium text-muted-foreground">
          <span className="sr-only">Status: </span>
          {statusLabels[listing.status]}
        </p>
        <Link
          href={`/listings/${listing.id}/edit`}
          aria-label={`Edit ${listing.title}`}
          className={buttonVariants({ variant: "outline", size: "sm" })}
        >
          <Pencil aria-hidden="true" />
          Edit
        </Link>
      </div>
    </div>
  );
}
