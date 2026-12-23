import {
  isProposalListing,
  type ProposalListing,
  type ProposalSide,
} from "./proposal-groups-client.ts";
import {
  parseProposalWithBuyer,
  type Proposal,
  type ProposalWithBuyer,
} from "./proposals.ts";

export type ProposalDetail = ProposalWithBuyer & {
  listing: ProposalListing;
  seller: ProposalWithBuyer["buyer"];
  /** Which side the signed-in user is on. */
  viewer: ProposalSide;
};

export class ProposalDetailRequestError extends Error {
  status: number;

  constructor(status: number) {
    super(`The proposal could not be loaded (HTTP ${status}).`);
    this.name = "ProposalDetailRequestError";
    this.status = status;
  }
}

/** Undefined when it does not exist, or belongs to other people. */
export async function fetchProposalDetail(
  baseUrl: string,
  id: string,
  sessionCookie: string,
  fetcher: typeof fetch = fetch,
): Promise<ProposalDetail | undefined> {
  const response = await fetcher(
    `${baseUrl.replace(/\/+$/, "")}/proposals/${encodeURIComponent(id)}`,
    {
      headers: { Cookie: sessionCookie },
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    },
  );
  // The API answers 422 when the address does not hold a proposal ID at all.
  if (response.status === 404 || response.status === 422) return undefined;
  if (!response.ok) throw new ProposalDetailRequestError(response.status);
  const body: unknown = await response.json();
  const proposal = parseProposalWithBuyer(body);
  const { listing, seller, viewer } = body as Record<string, unknown>;
  if (
    proposal.id !== id.toLowerCase() ||
    !isProposalListing(listing) ||
    listing.id !== proposal.listing_id ||
    typeof seller !== "object" ||
    seller === null ||
    (seller as Record<string, unknown>).id !== listing.publisher.id ||
    typeof (seller as Record<string, unknown>).name !== "string" ||
    !(viewer === "buyer" || viewer === "seller")
  ) {
    throw new Error("The API returned an invalid proposal detail.");
  }
  return body as ProposalDetail;
}

/**
 * Status changes, oldest first. A proposal starts as pending and changes at most
 * once, so its two timestamps are the whole history.
 */
export function proposalHistory(
  proposal: Proposal,
): { status: Proposal["status"]; at: string }[] {
  const created = { status: "pending" as const, at: proposal.created_at };
  return proposal.status === "pending"
    ? [created]
    : [created, { status: proposal.status, at: proposal.updated_at }];
}
