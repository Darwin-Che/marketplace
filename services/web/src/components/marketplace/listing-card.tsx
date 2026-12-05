import Image from "next/image";

export type Listing = {
  id: string;
  title: string;
  author: string;
  postedAt: string;
  postedAtLabel: string;
  price: string;
  coverImage: string;
  coverAlt: string;
};

export function ListingCard({ listing }: { listing: Listing }) {
  return (
    <article
      aria-labelledby={`listing-${listing.id}`}
      className="grid min-w-0 grid-cols-[88px_minmax(0,1fr)] items-start gap-3 rounded-xl border border-border bg-card p-3 shadow-[0_2px_8px_#20252204] sm:grid-cols-[112px_minmax(0,1fr)] sm:gap-4 sm:p-4"
    >
      <div className="relative aspect-square overflow-hidden rounded-lg bg-secondary">
        <Image
          src={listing.coverImage}
          alt={listing.coverAlt}
          fill
          sizes="(min-width: 640px) 112px, 88px"
          unoptimized
          className="object-cover"
        />
      </div>
      <div className="min-w-0 py-1 sm:py-2">
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2 sm:gap-x-6">
          <h2
            id={`listing-${listing.id}`}
            title={listing.title}
            className="line-clamp-2 text-base font-bold leading-snug tracking-[-0.3px] [overflow-wrap:anywhere] sm:text-lg"
          >
            {listing.title}
          </h2>
          <p className="shrink-0 whitespace-nowrap text-lg font-bold leading-snug tracking-[-0.5px] text-primary sm:text-xl">
            <span className="sr-only">Price: </span>
            {listing.price}
          </p>
          <p className="col-span-2 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1 text-xs leading-relaxed text-muted-foreground sm:text-sm">
            <span className="min-w-0 [overflow-wrap:anywhere]">{listing.author}</span>
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden="true">·</span>
              <time dateTime={listing.postedAt} className="shrink-0 whitespace-nowrap">
                {listing.postedAtLabel}
              </time>
            </span>
          </p>
        </div>
      </div>
    </article>
  );
}
