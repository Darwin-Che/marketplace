import type { Listing } from "@/lib/api";
import { ListingCard } from "@/components/marketplace/listing-card";
import { PublisherListingCard } from "@/components/marketplace/publisher-listing-card";

export function ListingGrid({
  listings,
  showPublisherControls = false,
}: {
  listings: Listing[];
  showPublisherControls?: boolean;
}) {
  return (
    <ul className="mx-auto grid max-w-[700px] grid-cols-1 gap-3 sm:gap-4 lg:max-w-none lg:grid-cols-2 lg:gap-5">
      {listings.map((listing) => (
        <li key={listing.id} className="min-w-0">
          {showPublisherControls ? (
            <PublisherListingCard listing={listing} />
          ) : (
            <ListingCard listing={listing} />
          )}
        </li>
      ))}
    </ul>
  );
}
