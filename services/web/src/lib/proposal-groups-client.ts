import type { ListingStatus } from "@/lib/api";
import { normalizePagination, type ListingsQuery } from "./listings/shared.ts";
import { parseProposalWithBuyer, type ProposalWithBuyer } from "./proposals.ts";

export type ProposalSide = "buyer" | "seller";

/** The little that a buyer may still see after the listing leaves the market. */
export type ProposalListing = {
  id: string;
  title: string;
  cover_image: string;
  status: ListingStatus;
  publisher: { id: string; name: string };
};

export type ProposalGroup = {
  listing: ProposalListing;
  proposals: ProposalWithBuyer[];
};

export type ProposalGroupsResponse = {
  items: ProposalGroup[];
  /** Pagination counts listings, not proposals. */
  total: number;
  limit: number;
  offset: number;
};

export class ProposalGroupsRequestError extends Error {
  status: number;

  constructor(status: number) {
    super(`Your proposals could not be loaded (HTTP ${status}).`);
    this.name = "ProposalGroupsRequestError";
    this.status = status;
  }
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function isProposalListing(value: unknown): value is ProposalListing {
  return (
    record(value) &&
    typeof value.id === "string" &&
    typeof value.title === "string" &&
    typeof value.cover_image === "string" &&
    ["available", "hidden", "sold", "archived"].includes(
      value.status as string,
    ) &&
    record(value.publisher) &&
    typeof value.publisher.id === "string" &&
    typeof value.publisher.name === "string"
  );
}

function parseGroup(value: unknown): ProposalGroup {
  if (
    !record(value) ||
    !isProposalListing(value.listing) ||
    !Array.isArray(value.proposals) ||
    value.proposals.length === 0
  ) {
    throw new Error("The API returned an invalid proposal group.");
  }
  const { listing } = value;
  const proposals = value.proposals.map(parseProposalWithBuyer);
  if (proposals.some((proposal) => proposal.listing_id !== listing.id)) {
    throw new Error("The API grouped a proposal under a different listing.");
  }
  return { listing, proposals };
}

/** Forward the session only to our internal backend; never cache personal results. */
export async function fetchProposalGroups(
  baseUrl: string,
  side: ProposalSide,
  sessionCookie: string,
  query: ListingsQuery = {},
  fetcher: typeof fetch = fetch,
): Promise<ProposalGroupsResponse> {
  const { limit, offset } = normalizePagination(query);
  const url = new URL(`${baseUrl.replace(/\/+$/, "")}/proposals/${side}`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));
  const response = await fetcher(url, {
    headers: { Cookie: sessionCookie },
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new ProposalGroupsRequestError(response.status);
  const body: unknown = await response.json();
  if (
    !record(body) ||
    !Array.isArray(body.items) ||
    !Number.isSafeInteger(body.total) ||
    (body.total as number) < body.items.length ||
    body.limit !== limit ||
    body.offset !== offset
  ) {
    throw new Error("The API returned an invalid proposal group list.");
  }
  return {
    items: body.items.map(parseGroup),
    total: body.total as number,
    limit,
    offset,
  };
}
