import Image from "next/image";
import { notFound, redirect } from "next/navigation";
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

  return (
    <>
      <BackToListings />
      <article className="grid gap-7 lg:grid-cols-2 lg:gap-12">
        <div className="relative aspect-square overflow-hidden rounded-2xl bg-secondary">
          {listing.cover_image ? (
            <Image
              src={listing.cover_image}
              alt={listing.title}
              fill
              sizes="(min-width: 1024px) 540px, 100vw"
              unoptimized
              className="object-cover"
            />
          ) : (
            <span className="absolute inset-0 flex items-center justify-center text-muted-foreground">
              No image
            </span>
          )}
        </div>
        <div className="py-2">
          <h1 className="text-3xl font-bold tracking-tight">{listing.title}</h1>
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
          <p className="mt-4 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>{listing.publisher.name}</span>
            <span aria-hidden="true">·</span>
            <RelativeTime dateTime={listing.created_at} />
          </p>
          <div className="mt-8 border-t border-border pt-6">
            <h2 className="font-semibold">About this item</h2>
            <p className="mt-3 whitespace-pre-wrap leading-relaxed text-muted-foreground">
              {listing.description ?? "No description provided."}
            </p>
          </div>
        </div>
      </article>
    </>
  );
}
