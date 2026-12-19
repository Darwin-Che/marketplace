import type { EditableListing, Listing, ListingsResponse } from "@/lib/api";
import type { ListingsQuery } from "./shared.ts";

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isListing(value: unknown): value is Listing {
  if (!record(value)) return false;
  const strings = ["id", "title", "cover_image", "created_at", "updated_at"];
  return (
    strings.every((field) => typeof value[field] === "string") &&
    Number.isFinite(Date.parse(value.created_at as string)) &&
    Number.isFinite(Date.parse(value.updated_at as string)) &&
    ["available", "hidden", "sold", "archived"].includes(
      value.status as string,
    ) &&
    (value.description === null || typeof value.description === "string") &&
    typeof value.price === "number" &&
    Number.isFinite(value.price) &&
    value.price >= 0 &&
    Number.isSafeInteger(value.quantity) &&
    (value.quantity as number) >= 1 &&
    record(value.publisher) &&
    typeof value.publisher.id === "string" &&
    typeof value.publisher.name === "string" &&
    Array.isArray(value.images) &&
    value.images.every((url) => typeof url === "string") &&
    record(value.region) &&
    ["id", "label", "state_code", "city"].every(
      (field) =>
        typeof (value.region as Record<string, unknown>)[field] === "string",
    ) &&
    (value.region.postal_code === null ||
      (typeof value.region.postal_code === "string" &&
        /^[0-9]{5}$/.test(value.region.postal_code))) &&
    Array.isArray(value.logistics) &&
    value.logistics.every(
      (entry) =>
        record(entry) &&
        ["pickup", "dropoff", "delivery"].includes(entry.method as string) &&
        (entry.max_distance_km === null ||
          (typeof entry.max_distance_km === "number" &&
            Number.isFinite(entry.max_distance_km) &&
            entry.max_distance_km > 0)),
    )
  );
}

export function parseListingResponse(data: unknown, id: string): Listing {
  if (!isListing(data) || data.id !== id || data.status !== "available") {
    throw new Error("Listings API returned an invalid listing response.");
  }
  return data;
}

export function parseViewerListingResponse(data: unknown, id: string): Listing {
  if (!isListing(data) || data.id !== id) {
    throw new Error("Listings API returned an invalid listing response.");
  }
  return data;
}

export function parseEditableListingResponse(
  data: unknown,
  id: string,
): EditableListing {
  const listing = parseViewerListingResponse(data, id);
  if (
    !record(data) ||
    !Array.isArray(data.image_ids) ||
    data.image_ids.length !== listing.images.length ||
    !data.image_ids.every((imageId) => typeof imageId === "string") ||
    new Set(data.image_ids).size !== data.image_ids.length
  ) {
    throw new Error("Listings API returned an invalid edit response.");
  }
  return data as EditableListing;
}

export function parseCreatedListingResponse(data: unknown): Listing {
  if (!isListing(data) || !["available", "hidden"].includes(data.status)) {
    throw new Error("Listings API returned an invalid creation response.");
  }
  return data;
}

export function parseListingsResponse(
  data: unknown,
  { limit, offset }: Required<ListingsQuery>,
): ListingsResponse {
  if (
    !record(data) ||
    !Array.isArray(data.items) ||
    !data.items.every(isListing) ||
    !Number.isSafeInteger(data.total) ||
    (data.total as number) < 0 ||
    data.limit !== limit ||
    data.offset !== offset ||
    data.items.length > limit ||
    data.items.length > Math.max(0, (data.total as number) - offset)
  ) {
    throw new Error("Listings API returned an invalid response.");
  }
  return data as ListingsResponse;
}
