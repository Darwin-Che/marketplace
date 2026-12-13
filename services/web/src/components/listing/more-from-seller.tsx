import Link from "next/link";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import type { Listing } from "@/lib/api";
import { getUserListings } from "@/lib/users";

const MAX_ITEMS = 4;

async function otherListings(listing: Listing): Promise<Listing[]> {
  try {
    const page = await getUserListings(listing.publisher.id, {
      limit: MAX_ITEMS + 1,
    });
    return (page?.items ?? [])
      .filter((item) => item.id !== listing.id)
      .slice(0, MAX_ITEMS);
  } catch {
    // This section is optional: the listing itself should still show.
    return [];
  }
}

/** Up to four other available listings from the same seller. */
export async function MoreFromSeller({ listing }: { listing: Listing }) {
  const items = await otherListings(listing);
  if (items.length === 0) return null;

  return (
    <section aria-labelledby="more-from-seller" className="mt-12">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="more-from-seller" className="text-xl font-bold tracking-tight">
          More from {listing.publisher.name}
        </h2>
        <Link
          href={`/users/${encodeURIComponent(listing.publisher.id)}`}
          className="shrink-0 rounded text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          View profile
        </Link>
      </div>
      <div className="mt-4">
        <ListingGrid listings={items} />
      </div>
    </section>
  );
}
