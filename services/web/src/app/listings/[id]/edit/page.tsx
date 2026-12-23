import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import Link from "next/link";
import { Suspense } from "react";
import { ListingProposals } from "@/components/proposals/listing-proposals";
import { ListingForm } from "@/components/publish/listing-form";
import { fetchListingForViewer } from "@/lib/listing-management-client";
import type { EditableListing } from "@/lib/api";

async function EditListing({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const session = (await cookies()).get("mp_session");
  if (!session) notFound();
  const listing = await fetchListingForViewer(
    process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api",
    id,
    `${session.name}=${session.value}`,
    true,
  );
  if (!listing) notFound();
  return (
    <>
      <ListingForm
        key={listing.id}
        initialListing={listing as EditableListing}
      />
      {/* Sold and hidden listings open here, so the seller needs them here too. */}
      <ListingProposals
        listingId={listing.id}
        sellerId={listing.publisher.id}
      />
    </>
  );
}

export default function EditListingPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <section aria-labelledby="edit-title" className="mx-auto max-w-3xl">
      <Link
        href="/my-listings"
        className="mb-5 inline-block text-sm font-medium text-primary"
      >
        Back to My listings
      </Link>
      <h1
        id="edit-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Edit listing
      </h1>
      <p className="mb-7 mt-2 text-sm text-muted-foreground sm:text-base">
        Update your listing details and status.
      </p>
      <Suspense
        fallback={
          <p role="status" className="text-muted-foreground">
            Loading listing…
          </p>
        }
      >
        <EditListing params={params} />
      </Suspense>
    </section>
  );
}
