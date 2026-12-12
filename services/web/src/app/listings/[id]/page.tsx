import Image from "next/image";
import { notFound } from "next/navigation";
import { BackToListings } from "@/components/navigation/back-to-listings";
import { RelativeTime } from "@/components/marketplace/relative-time";
import { demoListings } from "@/lib/demo-listings";

export function generateStaticParams() {
  return demoListings.map(({ id }) => ({ id }));
}

export default async function ListingPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const listing = demoListings.find((item) => item.id === id);
  if (!listing) notFound();

  return (
    <>
      <BackToListings />
      <article className="grid gap-7 lg:grid-cols-2 lg:gap-12">
        <div className="relative aspect-square overflow-hidden rounded-2xl bg-secondary">
          <Image
            src={listing.cover_image}
            alt={listing.title}
            fill
            sizes="(min-width: 1024px) 540px, 100vw"
            unoptimized
            className="object-cover"
          />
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
