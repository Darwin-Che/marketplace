import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ListingGrid } from "@/components/marketplace/listing-grid";
import { ProfileActions } from "@/components/profile/profile-actions";
import { ProfileHeader } from "@/components/profile/profile-header";
import { getPublicProfile, getUserListings } from "@/lib/users";

const PAGE_SIZE = 20;

type Params = Promise<{ id: string }>;
type SearchParams = Promise<{ page?: string | string[] }>;

function pageNumberFrom(raw: string | string[] | undefined): number {
  const parsed = Number((Array.isArray(raw) ? raw[0] : raw) ?? 1);
  const valid =
    Number.isSafeInteger(parsed) &&
    parsed >= 1 &&
    Number.isSafeInteger((parsed - 1) * PAGE_SIZE);
  return valid ? parsed : 1;
}

async function Profile({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: SearchParams;
}) {
  const { id } = await params;
  const pageNumber = pageNumberFrom((await searchParams).page);
  const offset = (pageNumber - 1) * PAGE_SIZE;
  const [profile, listings] = await Promise.all([
    getPublicProfile(id),
    getUserListings(id, { limit: PAGE_SIZE, offset }),
  ]);
  if (!profile || !listings) notFound();

  const profilePath = `/users/${encodeURIComponent(profile.id)}`;
  const nextOffset = listings.offset + listings.limit;

  return (
    <>
      <ProfileHeader profile={profile} />
      <ProfileActions userId={profile.id} />
      <section aria-labelledby="profile-listings" className="mt-10">
        <h2 id="profile-listings" className="text-xl font-bold tracking-tight">
          Listings{listings.total > 0 && ` (${listings.total})`}
        </h2>
        <div className="mt-4">
          {listings.items.length ? (
            <ListingGrid listings={listings.items} />
          ) : (
            <p role="status" className="text-muted-foreground">
              No items for sale right now.
            </p>
          )}
        </div>
        {(listings.offset > 0 || nextOffset < listings.total) && (
          <nav
            aria-label="Listings pagination"
            className="mt-7 flex justify-end gap-4 text-sm"
          >
            {listings.offset > 0 && (
              <Link
                className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
                href={
                  pageNumber === 2
                    ? profilePath
                    : `${profilePath}?page=${pageNumber - 1}`
                }
              >
                Previous
              </Link>
            )}
            {nextOffset < listings.total && (
              <Link
                className="rounded px-2 py-3 font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring"
                href={`${profilePath}?page=${pageNumber + 1}`}
              >
                Next
              </Link>
            )}
          </nav>
        )}
      </section>
    </>
  );
}

export default function UserProfilePage({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: SearchParams;
}) {
  return (
    <Suspense
      fallback={
        <p role="status" className="text-muted-foreground">
          Loading profile…
        </p>
      }
    >
      <Profile params={params} searchParams={searchParams} />
    </Suspense>
  );
}
