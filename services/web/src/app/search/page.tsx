import { Search } from "lucide-react";
import { Suspense } from "react";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import { createMockListingsClient } from "@/lib/listings/mock-client";

type SearchParams = Promise<{ q?: string | string[] }>;

async function SearchContent({ searchParams }: { searchParams: SearchParams }) {
  const { q } = await searchParams;
  const query = (Array.isArray(q) ? q[0] : q)?.trim() ?? "";
  const { items } = await createMockListingsClient().getListings({
    limit: 100,
  });
  const matches = items.filter((listing) =>
    `${listing.title} ${listing.description ?? ""}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );

  return (
    <>
      <form
        action="/search"
        role="search"
        aria-label="Find listings"
        className="mb-8 flex max-w-2xl flex-wrap gap-3"
      >
        <label htmlFor="listing-query" className="sr-only">
          Search listings
        </label>
        <input
          key={query}
          id="listing-query"
          type="search"
          name="q"
          defaultValue={query}
          placeholder="What are you looking for?"
          className="h-12 min-w-0 flex-1 rounded-lg border border-input bg-background px-4 outline-none focus:border-ring focus:ring-2 focus:ring-ring/20"
        />
        <button
          type="submit"
          className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          <Search size={18} aria-hidden="true" /> Search
        </button>
      </form>
      <p role="status" className="mb-5 text-sm text-muted-foreground">
        {query
          ? `${matches.length} result${matches.length === 1 ? "" : "s"} for “${query}”`
          : "Browse all listings or search for something specific."}
      </p>
      {matches.length ? (
        <ListingGrid listings={matches} />
      ) : (
        <div className="rounded-xl border border-dashed border-border px-6 py-12 text-center">
          <h2 className="text-lg font-semibold">No listings found</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Try a different keyword or a shorter search.
          </p>
        </div>
      )}
    </>
  );
}

export default function SearchPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  return (
    <section aria-labelledby="search-title">
      <h1
        id="search-title"
        className="mb-6 text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Search
      </h1>
      <Suspense
        fallback={
          <p role="status" className="text-muted-foreground">
            Loading search…
          </p>
        }
      >
        <SearchContent searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
