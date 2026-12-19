import type {
  EditableListing,
  ListingStatus,
  Logistics,
  region,
} from "@/lib/api";

export const MAX_LISTING_IMAGES = 5;
export const TITLE_LIMIT = 30;
export const DESCRIPTION_LIMIT = 1000;

// Match PostgreSQL and Pydantic limits without splitting surrogate pairs.
export function unicodeLength(value: string): number {
  return Array.from(value).length;
}

export function limitUnicode(value: string, limit: number): string {
  return Array.from(value).slice(0, limit).join("");
}

export type ListingImage = {
  id: string;
  url: string;
  name: string;
  file?: File;
  assetId?: string;
  uploaded?: boolean;
  status?: "queued" | "uploading" | "processing" | "ready" | "failed";
  progress?: number;
  error?: string;
};
export type DistanceMethod = Exclude<Logistics["method"], "pickup">;
export type ListingDraft = {
  images: ListingImage[];
  title: string;
  description: string;
  price: string;
  quantity: string;
  region: region | null;
  methods: Logistics["method"][];
  distances: Record<DistanceMethod, string>;
  status: ListingStatus;
};

export function createEmptyDraft(): ListingDraft {
  return {
    images: [],
    title: "",
    description: "",
    price: "",
    quantity: "",
    region: null,
    methods: [],
    distances: { dropoff: "", delivery: "" },
    status: "available",
  };
}

export function createListingDraft(listing: EditableListing): ListingDraft {
  const distances = { dropoff: "", delivery: "" };
  for (const option of listing.logistics) {
    if (option.method !== "pickup")
      distances[option.method] = String(option.max_distance_km ?? "");
  }
  return {
    images: listing.images.map((url, index) => ({
      id: listing.image_ids[index],
      assetId: listing.image_ids[index],
      url,
      name: `Image ${index + 1}`,
      status: "ready",
    })),
    title: listing.title,
    description: listing.description ?? "",
    price: String(listing.price),
    quantity: String(listing.quantity),
    region: listing.region,
    methods: listing.logistics.map((option) => option.method),
    distances,
    status: listing.status,
  };
}

/** Compare editable values, ignoring image upload progress and display metadata. */
export function hasListingChanges(
  draft: ListingDraft,
  listing: EditableListing,
): boolean {
  function values(value: ListingDraft) {
    return JSON.stringify({
      title: value.title,
      description: value.description,
      price: value.price,
      quantity: value.quantity,
      region: value.region?.id ?? null,
      images: value.images.map((image) => image.assetId ?? image.id),
      logistics: [...value.methods].sort().map((method) => ({
        method,
        distance: method === "pickup" ? null : value.distances[method],
      })),
      status: value.status,
    });
  }
  return values(draft) !== values(createListingDraft(listing));
}

export type DraftErrors = Partial<
  Record<
    Exclude<keyof ListingDraft, "distances"> | `${DistanceMethod}Distance`,
    string
  >
>;
export type ListingInput = {
  image_ids: string[];
  title: string;
  description: string;
  price: string;
  quantity: number;
  region_id: string;
  logistics: Logistics[];
  status: ListingStatus;
};

export type CreateListingInput = Omit<ListingInput, "status"> & {
  status: "available" | "hidden";
};

export function prepareListing(
  draft: ListingDraft,
):
  | { data: ListingInput; errors?: never }
  | { data?: never; errors: DraftErrors } {
  const errors: DraftErrors = {};
  if (!["available", "hidden", "sold", "archived"].includes(draft.status))
    errors.status = "Choose a valid listing status.";
  if (draft.images.length > MAX_LISTING_IMAGES)
    errors.images = "You can include up to 5 images.";
  else if (
    draft.images.some((image) => image.status !== "ready" || !image.assetId)
  )
    errors.images =
      "Wait for images to finish processing, or retry or remove failed images.";
  const title = draft.title.trim();
  const price = draft.price.trim() === "" ? 0 : Number(draft.price);
  const quantity = draft.quantity.trim() === "" ? 1 : Number(draft.quantity);

  if (!title) errors.title = "Enter a title.";
  else if (unicodeLength(title) > TITLE_LIMIT)
    errors.title = "Keep the title to 30 characters.";
  else if (/[\r\n]/.test(title)) errors.title = "Keep the title on one line.";
  if (!draft.description.trim()) errors.description = "Enter a description.";
  else if (unicodeLength(draft.description) > DESCRIPTION_LIMIT)
    errors.description = "Keep the description to 1000 characters.";
  if (
    !Number.isFinite(price) ||
    price < 0 ||
    price > 9999999999.99 ||
    Number(price.toFixed(2)) !== price
  )
    errors.price =
      "Enter a price from 0 to 9,999,999,999.99 with up to 2 decimal places.";
  if (!Number.isSafeInteger(quantity) || quantity < 1 || quantity > 2147483647)
    errors.quantity = "Enter a whole number of copies from 1 to 2,147,483,647.";
  if (!draft.region) errors.region = "Select a region from the suggestions.";
  if (
    !draft.methods.length ||
    draft.methods.some(
      (method) => !["pickup", "dropoff", "delivery"].includes(method),
    )
  ) {
    errors.methods = "Choose at least one logistics method.";
  }
  for (const method of ["dropoff", "delivery"] as const) {
    const distance = Number(draft.distances[method]);
    if (
      draft.methods.includes(method) &&
      (!Number.isFinite(distance) || distance <= 0)
    ) {
      errors[`${method}Distance`] =
        "Enter a preferred distance greater than 0 km.";
    }
  }

  if (Object.keys(errors).length) return { errors };

  return {
    data: {
      image_ids: draft.images.map((image) => image.assetId!),
      title,
      description: draft.description,
      price: price.toFixed(2),
      quantity,
      region_id: draft.region!.id,
      status: draft.status,
      logistics: [...new Set(draft.methods)].map((method) => ({
        method,
        max_distance_km:
          method === "pickup" ? null : Number(draft.distances[method]),
      })),
    },
  };
}

export function moveImage(
  images: ListingImage[],
  id: string,
  targetId: string,
): ListingImage[] {
  const from = images.findIndex((image) => image.id === id);
  const to = images.findIndex((image) => image.id === targetId);
  if (from < 0 || to < 0 || from === to) return images;
  const reordered = [...images];
  const [image] = reordered.splice(from, 1);
  reordered.splice(to, 0, image);
  return reordered;
}
