import { Search } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import { searchListings } from "@/lib/listings";
import { SEARCH_QUERY_LIMIT } from "@/lib/listings/shared";

const PAGE_SIZE = 20;
type SearchParams = Promise<{
  q?: string | string[];
  page?: string | string[];
}>;

async function SearchContent({ searchParams }: { searchParams: SearchParams }) {
  const { q, page } = await searchParams;
  const query = (Array.isArray(q) ? q[0] : q)?.trim() ?? "";
  const parsedPage = Number(Array.isArray(page) ? page[0] : page);
  const pageNumber =
    Number.isSafeInteger(parsedPage) &&
    parsedPage >= 1 &&
    Number.isSafeInteger((parsedPage - 1) * PAGE_SIZE)
      ? parsedPage
      : 1;
  const offset = (pageNumber - 1) * PAGE_SIZE;
  const results =
    Array.from(query).length > SEARCH_QUERY_LIMIT
      ? null
      : await searchListings(query, { limit: PAGE_SIZE, offset });

  function pageHref(number: number) {
    return {
      pathname: "/search",
      query: { q: query, page: number },
    };
  }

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
          maxLength={SEARCH_QUERY_LIMIT}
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
      {!results ? (
        <p role="alert">
          Use at most {SEARCH_QUERY_LIMIT} characters in your search.
        </p>
      ) : (
        <>
          <p role="status" className="mb-5 text-sm text-muted-foreground">
            {query
              ? `${results.total} result${results.total === 1 ? "" : "s"} for “${query}”`
              : "Browse all listings or search for something specific."}
          </p>
          {results.items.length ? (
            <ListingGrid listings={results.items} />
          ) : (
            <div className="rounded-xl border border-dashed border-border px-6 py-12 text-center">
              <h2 className="text-lg font-semibold">
                {results.total
                  ? "No listings on this page"
                  : "No listings found"}
              </h2>
              <p className="mt-2 text-sm text-muted-foreground">
                {results.total
                  ? "Go back to the first page to see matching listings."
                  : "Try a different keyword or a shorter search."}
              </p>
            </div>
          )}
          {(offset > 0 || results.total > PAGE_SIZE) && (
            <nav
              aria-label="Search results pagination"
              className="mt-7 flex items-center justify-between gap-4 text-sm"
            >
              {offset > 0 && (
                <Link
                  className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
                  href={pageHref(results.items.length ? pageNumber - 1 : 1)}
                >
                  {results.items.length ? "Previous" : "First page"}
                </Link>
              )}
              {offset + PAGE_SIZE < results.total && (
                <Link
                  className="ml-auto rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
                  href={pageHref(pageNumber + 1)}
                >
                  Next
                </Link>
              )}
            </nav>
          )}
        </>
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
