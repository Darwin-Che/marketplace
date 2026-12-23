import { notFound, redirect } from "next/navigation";
import { Suspense } from "react";
import { ListingActions } from "@/components/listing/listing-actions";
import { ListingDescription } from "@/components/listing/listing-description";
import { ListingFacts } from "@/components/listing/listing-facts";
import { ListingGallery } from "@/components/listing/listing-gallery";
import { MoreFromSeller } from "@/components/listing/more-from-seller";
import { SellerCard } from "@/components/listing/seller-card";
import { ListingProposals } from "@/components/proposals/listing-proposals";
import { BackToListings } from "@/components/navigation/back-to-listings";
import { RelativeTime } from "@/components/marketplace/relative-time";
import { createMockListingsClient } from "@/lib/listings/mock-client";
import { getListing } from "@/lib/listings";

export async function generateStaticParams() {
  const { items } = await createMockListingsClient().getListings({
    limit: 100,
  });
  return items.map(({ id }) => ({ id }));
}

export default async function ListingPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const listing = await getListing(id);
  if (!listing) notFound();
  if (listing.status !== "available") redirect(`/listings/${id}/edit`);
  // A listing without photos has an empty cover, and the gallery says so.
  const photos = listing.images.length
    ? listing.images
    : [listing.cover_image].filter(Boolean);

  return (
    <>
      <BackToListings />
      <article className="grid gap-7 lg:grid-cols-2 lg:gap-12">
        <ListingGallery images={photos} title={listing.title} />
        <div className="py-2">
          <h1 className="text-3xl font-bold tracking-tight [overflow-wrap:anywhere]">
            {listing.title}
          </h1>
          <p className="mt-4 text-2xl font-bold text-primary">
            {listing.price === 0
              ? "Free"
              : new Intl.NumberFormat("en-US", {
                  style: "currency",
                  currency: "USD",
                  maximumFractionDigits: 2,
                  minimumFractionDigits: 0,
                }).format(listing.price)}
          </p>
          <p className="mt-2 text-sm text-muted-foreground">
            Posted <RelativeTime dateTime={listing.created_at} />
          </p>
          <ListingFacts listing={listing} />
          <ListingActions
            listingId={listing.id}
            listingTitle={listing.title}
            sellerId={listing.publisher.id}
            sellerName={listing.publisher.name}
            listingImage={photos[0] ?? ""}
            listingPrice={listing.price}
          />
          <SellerCard seller={listing.publisher} />
          <div className="mt-8 border-t border-border pt-6">
            <h2 className="font-semibold">About this item</h2>
            <ListingDescription text={listing.description} />
          </div>
        </div>
      </article>
      <ListingProposals
        listingId={listing.id}
        sellerId={listing.publisher.id}
      />
      <Suspense fallback={null}>
        <MoreFromSeller listing={listing} />
      </Suspense>
    </>
  );
}
