"use client";

import Image from "next/image";
import { CheckCircle2, Plus } from "lucide-react";
import type { Ref } from "react";
import type { Listing } from "@/lib/api";

type Props = {
  listing: Listing;
  onReset: () => void;
  focusRef: Ref<HTMLDivElement>;
};

export function ListingCreatedPreview({ listing, onReset, focusRef }: Props) {
  return (
    <div
      ref={focusRef}
      tabIndex={-1}
      className="rounded-2xl border border-primary/25 bg-card p-5 outline-none sm:p-8"
    >
      <div
        role="status"
        className="flex items-center gap-2 font-semibold text-primary"
      >
        <CheckCircle2 size={22} aria-hidden="true" /> Listing created
      </div>
      <p className="mt-2 text-sm text-muted-foreground">
        {listing.status === "hidden"
          ? "Your listing has been saved with Hidden status."
          : "Your listing has been published."}
      </p>
      <div className="relative mt-6 aspect-video overflow-hidden rounded-xl bg-secondary">
        {listing.cover_image ? (
          <Image
            src={listing.cover_image}
            alt={listing.title}
            fill
            sizes="(min-width: 768px) 700px, 90vw"
            unoptimized
            className="object-contain"
          />
        ) : (
          <span className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">
            No image
          </span>
        )}
      </div>
      <div className="mt-5 flex flex-wrap items-start justify-between gap-3">
        <h2 className="break-words text-xl font-bold">{listing.title}</h2>
        <span className="rounded-full bg-accent px-3 py-1 text-xs font-semibold text-primary">
          {listing.status === "hidden" ? "Hidden" : "Available"}
        </span>
      </div>
      <p className="mt-3 text-lg font-semibold text-primary">
        {listing.price === 0
          ? "Free"
          : new Intl.NumberFormat("en-US", {
              style: "currency",
              currency: "USD",
            }).format(listing.price)}
      </p>
      <p className="mt-2 text-sm text-muted-foreground">
        {listing.quantity} {listing.quantity === 1 ? "copy" : "copies"} ·{" "}
        {listing.images.length}{" "}
        {listing.images.length === 1 ? "image" : "images"}
      </p>
      <p className="mt-4 whitespace-pre-wrap break-words text-sm leading-relaxed">
        {listing.description}
      </p>
      <dl className="mt-5 space-y-2 border-t border-border pt-4 text-sm">
        <div>
          <dt className="inline font-semibold">Region: </dt>
          <dd className="inline">{listing.region.label}</dd>
        </div>
        <div>
          <dt className="font-semibold">Logistics:</dt>
          <dd>
            <ul className="mt-1 space-y-1 capitalize">
              {listing.logistics.map(({ method, max_distance_km }) => (
                <li key={method}>
                  {method}
                  {max_distance_km !== null ? ` · ${max_distance_km} km` : ""}
                </li>
              ))}
            </ul>
          </dd>
        </div>
      </dl>
      <button
        type="button"
        onClick={onReset}
        className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        <Plus size={18} aria-hidden="true" /> Create another listing
      </button>
    </div>
  );
}
