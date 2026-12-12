import Link from "next/link";
import { Suspense } from "react";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import { getListings } from "@/lib/listings";

type SearchParams = Promise<{ offset?: string | string[] }>;

async function HomeListings({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const rawOffset = Array.isArray(params.offset)
    ? params.offset[0]
    : params.offset;
  const parsedOffset = Number(rawOffset ?? 0);
  const offset =
    Number.isSafeInteger(parsedOffset) && parsedOffset >= 0 ? parsedOffset : 0;
  const page = await getListings({ limit: 20, offset });
  const nextOffset = page.offset + page.limit;

  return (
    <>
      {page.items.length ? (
        <ListingGrid listings={page.items} />
      ) : (
        <p role="status" className="text-muted-foreground">
          No listings found.
        </p>
      )}
      <nav
        aria-label="Listings pagination"
        className="mt-7 flex items-center justify-between gap-4 text-sm"
      >
        <p className="text-muted-foreground">
          {page.items.length
            ? `${page.offset + 1}–${page.offset + page.items.length} of ${page.total} listings`
            : `${page.total} listings`}
        </p>
        <div className="flex gap-4">
          {page.offset > 0 && (
            <Link
              className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
              href={`/?offset=${Math.max(0, page.offset - page.limit)}`}
            >
              Previous
            </Link>
          )}
          {nextOffset < page.total && (
            <Link
              className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
              href={`/?offset=${nextOffset}`}
            >
              Next
            </Link>
          )}
        </div>
      </nav>
    </>
  );
}

export default function Home({ searchParams }: { searchParams: SearchParams }) {
  return (
    <section aria-labelledby="discover-title">
      <h1
        id="discover-title"
        className="mb-7 text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Discover
      </h1>
      <Suspense
        fallback={
          <p role="status" className="text-muted-foreground">
            Loading listings…
          </p>
        }
      >
        <HomeListings searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
