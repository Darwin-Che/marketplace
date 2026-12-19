import type { EditableListing } from "@/lib/api";
import type { ListingInput } from "./publish-listing.ts";
import { listingFailure } from "./create-listing.ts";
import { parseEditableListingResponse } from "./listings/response.ts";

export type UpdateListingInput = ListingInput;

export async function saveListing(
  id: string,
  input: UpdateListingInput,
  fetcher: typeof fetch = fetch,
): Promise<EditableListing> {
  const response = await fetcher(`/api/listings/${encodeURIComponent(id)}`, {
    method: "PUT",
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw await listingFailure(response, input, "save");
  return parseEditableListingResponse(await response.json(), id);
}
