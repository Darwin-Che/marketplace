import Link from "next/link";
import { Suspense } from "react";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import { getListings } from "@/lib/listings";

const PAGE_SIZE = 20;

type SearchParams = Promise<{ page?: string | string[] }>;

async function HomeListings({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const rawPage = Array.isArray(params.page) ? params.page[0] : params.page;
  const parsedPage = Number(rawPage ?? 1);
  const pageNumber =
    Number.isSafeInteger(parsedPage) &&
    parsedPage >= 1 &&
    Number.isSafeInteger((parsedPage - 1) * PAGE_SIZE)
      ? parsedPage
      : 1;
  const offset = (pageNumber - 1) * PAGE_SIZE;
  const page = await getListings({ limit: PAGE_SIZE, offset });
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
              href={pageNumber === 2 ? "/" : `/?page=${pageNumber - 1}`}
            >
              Previous
            </Link>
          )}
          {nextOffset < page.total && (
            <Link
              className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
              href={`/?page=${pageNumber + 1}`}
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
