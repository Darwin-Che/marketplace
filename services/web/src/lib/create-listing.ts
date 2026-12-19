import type { Listing } from "@/lib/api";
import type { CreateListingInput, DraftErrors } from "./publish-listing.ts";
import { parseCreatedListingResponse } from "./listings/response.ts";

export class ListingRequestError extends Error {
  fields: DraftErrors;

  constructor(message: string, fields: DraftErrors = {}) {
    super(message);
    this.name = "ListingRequestError";
    this.fields = fields;
  }
}

export async function createListing(
  input: CreateListingInput,
  idempotencyKey: string,
  fetcher: typeof fetch = fetch,
): Promise<Listing> {
  const response = await fetcher("/api/listings", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify(input),
  });
  if (response.ok) return parseCreatedListingResponse(await response.json());
  if (response.status === 401)
    throw new ListingRequestError("Please sign in before creating a listing.");
  if (response.status === 403)
    throw new ListingRequestError("Your account cannot create listings.");
  if (response.status === 409)
    throw new ListingRequestError(
      "This submission key was already used with different details. Edit the form or start a new listing.",
    );

  const fields: DraftErrors = {};
  let message = "Your listing could not be created. Please try again.";
  if (response.status === 422) {
    message = "Please check the highlighted fields.";
    const body = await response.json().catch(() => null);
    if (Array.isArray(body?.detail)) {
      for (const error of body.detail) {
        if (!Array.isArray(error.loc) || typeof error.msg !== "string")
          continue;
        const field = error.loc[1];
        if (["title", "description", "price", "quantity"].includes(field)) {
          fields[field as "title" | "description" | "price" | "quantity"] =
            error.msg;
        } else if (field === "region_id") {
          fields.region = error.msg;
        } else if (field === "image_ids") {
          fields.images = error.msg;
        } else if (field === "logistics") {
          const method = input.logistics[error.loc[2]]?.method;
          if (method === "dropoff" || method === "delivery") {
            fields[`${method}Distance`] = error.msg;
          } else {
            fields.methods = error.msg;
          }
        }
      }
    }
    if (!Object.keys(fields).length)
      message = "Some listing details are invalid. Please review the form.";
  }
  throw new ListingRequestError(message, fields);
}

/** Keep a failed submission's key for retries; edits or success start a new request. */
export function createListingSubmitter(fetcher: typeof fetch = fetch) {
  let pending: { payload: string; key: string } | undefined;
  return async (input: CreateListingInput): Promise<Listing> => {
    const payload = JSON.stringify(input);
    if (!pending || pending.payload !== payload) {
      pending = { payload, key: crypto.randomUUID() };
    }
    const attempt = pending;
    const listing = await createListing(input, attempt.key, fetcher);
    if (pending === attempt) pending = undefined;
    return listing;
  };
}
