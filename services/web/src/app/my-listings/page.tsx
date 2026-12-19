import { cookies } from "next/headers";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import {
  fetchMyListings,
  MyListingsRequestError,
} from "@/lib/my-listings-client";

const PAGE_SIZE = 20;
type SearchParams = Promise<{ page?: string | string[] }>;

async function MyListings({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  const rawPage = Array.isArray(params.page) ? params.page[0] : params.page;
  const parsedPage = Number(rawPage ?? 1);
  const pageNumber =
    Number.isSafeInteger(parsedPage) &&
    parsedPage >= 1 &&
    Number.isSafeInteger((parsedPage - 1) * PAGE_SIZE)
      ? parsedPage
      : 1;
  const href =
    pageNumber === 1 ? "/my-listings" : `/my-listings?page=${pageNumber}`;
  const signInHref = `/signin?next=${encodeURIComponent(href)}`;
  const session = (await cookies()).get("mp_session");
  if (!session) redirect(signInHref);

  let page;
  try {
    page = await fetchMyListings(
      process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api",
      `${session.name}=${session.value}`,
      { limit: PAGE_SIZE, offset: (pageNumber - 1) * PAGE_SIZE },
    );
  } catch (error) {
    if (error instanceof MyListingsRequestError && error.status === 401) {
      redirect(signInHref);
    }
    return (
      <div role="alert" className="text-muted-foreground">
        <p>
          {error instanceof MyListingsRequestError && error.status === 403
            ? "Your account cannot access listings."
            : "Your listings could not be loaded. Please try again."}
        </p>
        <Link
          href={href}
          className="mt-3 inline-block font-medium text-primary"
        >
          Try again
        </Link>
      </div>
    );
  }

  return (
    <>
      {page.items.length ? (
        <ListingGrid listings={page.items} showPublisherControls />
      ) : (
        <div role="status" className="text-muted-foreground">
          <p>
            {page.total
              ? "No listings on this page."
              : "You haven’t published any listings yet."}
          </p>
          <Link
            href="/publish"
            className="mt-3 inline-block font-medium text-primary"
          >
            Publish a listing
          </Link>
        </div>
      )}
      <nav
        aria-label="My listings pagination"
        className="mt-7 flex items-center justify-between gap-4 text-sm"
      >
        <p className="text-muted-foreground">
          {page.items.length
            ? `${page.offset + 1}–${page.offset + page.items.length} of ${page.total} listings`
            : `${page.total} listings`}
        </p>
        <div className="flex gap-4">
          {pageNumber > 1 && (
            <Link
              className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
              href={
                pageNumber === 2
                  ? "/my-listings"
                  : `/my-listings?page=${pageNumber - 1}`
              }
            >
              Previous
            </Link>
          )}
          {page.offset + page.limit < page.total && (
            <Link
              className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
              href={`/my-listings?page=${pageNumber + 1}`}
            >
              Next
            </Link>
          )}
        </div>
      </nav>
    </>
  );
}

export default function MyListingsPage({
  searchParams,
}: {
  searchParams: SearchParams;
}) {
  return (
    <section aria-labelledby="my-listings-title">
      <h1
        id="my-listings-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        My listings
      </h1>
      <p className="mb-7 mt-2 text-muted-foreground">
        Your published listings, newest first.
      </p>
      <Suspense
        fallback={
          <p role="status" className="text-muted-foreground">
            Loading your listings…
          </p>
        }
      >
        <MyListings searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
