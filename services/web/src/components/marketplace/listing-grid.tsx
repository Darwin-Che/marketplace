import type { Listing } from "@/lib/api";
import { ListingCard } from "@/components/marketplace/listing-card";

export function ListingGrid({ listings }: { listings: Listing[] }) {
  return (
    <ul className="mx-auto grid max-w-[700px] grid-cols-1 gap-3 sm:gap-4 lg:max-w-none lg:grid-cols-2 lg:gap-5">
      {listings.map((listing) => (
        <li key={listing.id} className="min-w-0">
          <ListingCard listing={listing} />
        </li>
      ))}
    </ul>
  );
}
