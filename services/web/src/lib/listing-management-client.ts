import {
  parseEditableListingResponse,
  parseViewerListingResponse,
} from "./listings/response.ts";

/** Session-specific reads always go to the real API and are never cached. */
export async function fetchListingForViewer(
  baseUrl: string,
  id: string,
  cookie: string,
  forEdit = false,
  fetcher: typeof fetch = fetch,
) {
  const url = `${baseUrl.replace(/\/+$/, "")}/listings/${encodeURIComponent(id)}${forEdit ? "/edit" : ""}`;
  const response = await fetcher(url, {
    headers: { Cookie: cookie },
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
  });
  if ([401, 403, 404, 422].includes(response.status)) return undefined;
  if (!response.ok)
    throw new Error(`Listings API returned HTTP ${response.status}.`);
  const body = await response.json();
  return forEdit
    ? parseEditableListingResponse(body, id)
    : parseViewerListingResponse(body, id);
}
