import type { Listing, Logistics, region } from "@/lib/api";

export const MAX_LISTING_IMAGES = 5;
export const TITLE_LIMIT = 30;
export const DESCRIPTION_LIMIT = 1000;

const segmenter = new Intl.Segmenter("en", { granularity: "grapheme" });

export function unicodeLength(value: string): number {
  return Array.from(segmenter.segment(value)).length;
}

export function limitUnicode(value: string, limit: number): string {
  return Array.from(segmenter.segment(value))
    .slice(0, limit)
    .map(({ segment }) => segment)
    .join("");
}

export type ListingImage = { id: string; url: string; name: string };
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
  hidden: boolean;
};

export type DraftErrors = Partial<
  Record<
    Exclude<keyof ListingDraft, "distances"> | `${DistanceMethod}Distance`,
    string
  >
>;
export type CreateListingInput = Omit<
  Listing,
  "id" | "publisher" | "created_at" | "updated_at" | "status"
> & {
  status: "available" | "hidden";
};

export function prepareListing(
  draft: ListingDraft,
):
  | { data: CreateListingInput; errors?: never }
  | { data?: never; errors: DraftErrors } {
  const errors: DraftErrors = {};
  const title = draft.title.trim();
  const price = draft.price.trim() === "" ? 0 : Number(draft.price);
  const quantity = draft.quantity.trim() === "" ? 1 : Number(draft.quantity);

  if (!draft.images.length)
    errors.images = "Add at least one image for the cover.";
  else if (draft.images.length > MAX_LISTING_IMAGES)
    errors.images = "You can include up to 5 images.";
  if (!title) errors.title = "Enter a title.";
  else if (unicodeLength(title) > TITLE_LIMIT)
    errors.title = "Keep the title to 30 characters.";
  else if (/[\r\n]/.test(title)) errors.title = "Keep the title on one line.";
  if (!draft.description.trim()) errors.description = "Enter a description.";
  else if (unicodeLength(draft.description) > DESCRIPTION_LIMIT)
    errors.description = "Keep the description to 1000 characters.";
  if (!Number.isFinite(price) || price < 0)
    errors.price = "Enter a price of 0 or more.";
  if (!Number.isSafeInteger(quantity) || quantity < 1)
    errors.quantity = "Enter a whole number of copies, at least 1.";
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
      title,
      description: draft.description,
      price,
      quantity,
      region: draft.region!,
      status: draft.hidden ? "hidden" : "available",
      cover_image: draft.images[0].url,
      images: draft.images.map(({ url }) => url),
      logistics: [...new Set(draft.methods)].map((method) => ({
        method,
        max_distance_km:
          method === "pickup" ? null : Number(draft.distances[method]),
      })),
    },
  };
}

/** A local response only: no upload, persistence, or backend request. */
export async function createMockListing(
  input: CreateListingInput,
): Promise<Listing> {
  const now = new Date().toISOString();
  return {
    ...input,
    id: crypto.randomUUID(),
    publisher: { id: "preview-user", name: "You" },
    created_at: now,
    updated_at: now,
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
