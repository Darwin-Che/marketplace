import Image from "next/image";
import Link from "next/link";
import type { Listing } from "@/lib/api";
import { RelativeTime } from "@/components/marketplace/relative-time";
import { cn } from "@/lib/utils";

const priceFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 2,
  minimumFractionDigits: 0,
});

export function ListingCard({
  listing,
  className,
}: {
  listing: Listing;
  className?: string;
}) {
  return (
    <article
      aria-labelledby={`listing-${listing.id}`}
      className={cn(
        "relative grid min-w-0 grid-cols-[88px_minmax(0,1fr)] items-start gap-3 rounded-xl border border-border bg-card p-3 shadow-[0_2px_8px_#20252204] transition-colors hover:border-ring/50 sm:grid-cols-[112px_minmax(0,1fr)] sm:gap-4 sm:p-4",
        className,
      )}
    >
      <div className="relative aspect-square overflow-hidden rounded-lg bg-secondary">
        {listing.cover_image ? (
          <Image
            src={listing.cover_image}
            alt={listing.title}
            fill
            sizes="(min-width: 640px) 112px, 88px"
            unoptimized
            className="object-cover"
          />
        ) : (
          <span className="absolute inset-0 flex items-center justify-center text-xs text-muted-foreground">
            No image
          </span>
        )}
      </div>
      <div className="min-w-0 py-1 sm:py-2">
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2 sm:gap-x-6">
          <h2
            id={`listing-${listing.id}`}
            title={listing.title}
            className="line-clamp-2 text-base font-bold leading-snug tracking-[-0.3px] [overflow-wrap:anywhere] sm:text-lg"
          >
            <Link
              href={`/listings/${listing.id}`}
              className="rounded-sm after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-offset-2 focus-visible:after:outline-ring"
            >
              {listing.title}
            </Link>
          </h2>
          <p className="shrink-0 whitespace-nowrap text-lg font-bold leading-snug tracking-[-0.5px] text-primary sm:text-xl">
            <span className="sr-only">Price: </span>
            {listing.price === 0
              ? "Free"
              : priceFormatter.format(listing.price)}
          </p>
          <p className="col-span-2 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1 text-xs leading-relaxed text-muted-foreground sm:text-sm">
            <span className="min-w-0 [overflow-wrap:anywhere]">
              {listing.publisher.name}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden="true">·</span>
              <RelativeTime dateTime={listing.created_at} />
            </span>
          </p>
        </div>
      </div>
    </article>
  );
}
