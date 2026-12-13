import { Boxes, MapPin, Truck } from "lucide-react";
import type { Listing } from "@/lib/api";
import {
  logisticsLabel,
  quantityLabel,
  regionLabel,
} from "@/lib/listing/format";

/** Where the item is, how it can change hands, and how many are left. */
export function ListingFacts({ listing }: { listing: Listing }) {
  const quantity = quantityLabel(listing.quantity);
  return (
    <dl className="mt-6 grid gap-3 text-sm">
      <div className="flex items-start gap-2">
        <dt className="flex shrink-0 items-center gap-2 text-muted-foreground">
          <MapPin size={18} aria-hidden="true" />
          <span className="sr-only">Location</span>
        </dt>
        <dd>{regionLabel(listing.region)}</dd>
      </div>
      {listing.logistics.length > 0 && (
        <div className="flex items-start gap-2">
          <dt className="flex shrink-0 items-center gap-2 text-muted-foreground">
            <Truck size={18} aria-hidden="true" />
            <span className="sr-only">How to get it</span>
          </dt>
          <dd>
            <ul className="flex flex-wrap gap-2">
              {listing.logistics.map((option) => (
                <li
                  key={option.method}
                  className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground"
                >
                  {logisticsLabel(option)}
                </li>
              ))}
            </ul>
          </dd>
        </div>
      )}
      {quantity && (
        <div className="flex items-start gap-2">
          <dt className="flex shrink-0 items-center gap-2 text-muted-foreground">
            <Boxes size={18} aria-hidden="true" />
            <span className="sr-only">Quantity</span>
          </dt>
          <dd>{quantity}</dd>
        </div>
      )}
    </dl>
  );
}
