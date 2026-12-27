import type { Listing } from "@/lib/api";
import type { PublicProfile } from "@/lib/users";

export type ProposalInput = {
  listing_id: string;
  quantity: number;
  total_price: string;
  logistic_method: "pickup" | "dropoff" | "delivery";
  comment: string | null;
};

export type Proposal = ProposalInput & {
  id: string;
  buyer_id: string;
  status: "pending" | "accepted" | "rejected" | "withdrawn" | "outofstock";
  created_at: string;
  updated_at: string;
};

export type ProposalWithBuyer = Proposal & {
  buyer: Pick<PublicProfile, "id" | "name" | "avatar_url">;
};

export type ProposalsPage = {
  items: ProposalWithBuyer[];
  total: number;
};

export const PROPOSAL_STATUS_LABELS: Record<Proposal["status"], string> = {
  pending: "Pending",
  accepted: "Accepted",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
  outofstock: "Out of stock",
};

const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export function formatOffer(totalPrice: string): string {
  return money.format(Number(totalPrice));
}

export type ProposalErrors = Partial<
  Record<"quantity" | "total_price" | "logistic_method" | "comment", string>
>;
export type ProposalDraft = {
  quantity: string;
  total_price: string;
  logistic_method: string;
  comment: string;
};

export function proposalDraft(listing: Listing): ProposalDraft {
  return {
    quantity: "1",
    total_price: listing.price.toFixed(2),
    logistic_method: listing.logistics[0]?.method ?? "",
    comment: "",
  };
}

export function prepareProposal(
  draft: ProposalDraft,
  listing: Listing,
):
  | { data: ProposalInput; errors?: never }
  | { data?: never; errors: ProposalErrors } {
  const errors: ProposalErrors = {};
  const quantity = Number(draft.quantity);
  if (
    !draft.quantity.trim() ||
    !Number.isSafeInteger(quantity) ||
    quantity < 1 ||
    quantity > Math.min(listing.quantity, 2147483647)
  ) {
    errors.quantity = `Choose a whole number from 1 to ${listing.quantity}.`;
  }
  const price = draft.total_price.trim();
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(price))
    errors.total_price =
      "Enter a total price from 0 to 9,999,999,999.99 with up to 2 decimal places.";
  if (!listing.logistics.some(({ method }) => method === draft.logistic_method))
    errors.logistic_method = "Choose a method offered by the seller.";
  if ([...draft.comment].length > 1000)
    errors.comment = "Keep your comment to 1000 characters.";
  if (Object.keys(errors).length) return { errors };
  const [whole, fraction = ""] = price.split(".");
  return {
    data: {
      listing_id: listing.id,
      quantity,
      total_price: `${whole.replace(/^0+(?=\d)/, "")}.${fraction.padEnd(2, "0")}`,
      logistic_method:
        draft.logistic_method as ProposalInput["logistic_method"],
      comment: draft.comment.trim() ? draft.comment : null,
    },
  };
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

export function parseProposal(value: unknown): Proposal {
  if (
    !record(value) ||
    !["id", "listing_id", "buyer_id", "created_at", "updated_at"].every(
      (key) => typeof value[key] === "string",
    ) ||
    !Number.isFinite(Date.parse(value.created_at as string)) ||
    !Number.isFinite(Date.parse(value.updated_at as string)) ||
    !Number.isSafeInteger(value.quantity) ||
    (value.quantity as number) < 1 ||
    typeof value.total_price !== "string" ||
    !/^\d{1,10}\.\d{2}$/.test(value.total_price) ||
    !["pickup", "dropoff", "delivery"].includes(
      value.logistic_method as string,
    ) ||
    !["pending", "accepted", "rejected", "withdrawn", "outofstock"].includes(
      value.status as string,
    ) ||
    !(value.comment === null || typeof value.comment === "string")
  ) {
    throw new Error("The API returned an invalid proposal response.");
  }
  return value as Proposal;
}

export function parseProposalWithBuyer(value: unknown): ProposalWithBuyer {
  const proposal = parseProposal(value);
  const { buyer } = value as Record<string, unknown>;
  if (
    !record(buyer) ||
    buyer.id !== proposal.buyer_id ||
    typeof buyer.name !== "string" ||
    !(buyer.avatar_url === null || typeof buyer.avatar_url === "string")
  ) {
    throw new Error("The API returned an invalid proposal buyer.");
  }
  return proposal as ProposalWithBuyer;
}

export class ProposalRequestError extends Error {
  fields: ProposalErrors;
  status: number;
  constructor(message: string, status: number, fields: ProposalErrors = {}) {
    super(message);
    this.name = "ProposalRequestError";
    this.status = status;
    this.fields = fields;
  }
}

async function failure(response: Response): Promise<ProposalRequestError> {
  const body: unknown = await response.json().catch(() => null);
  const fields: ProposalErrors = {};
  if (record(body) && Array.isArray(body.detail)) {
    for (const error of body.detail) {
      if (
        record(error) &&
        Array.isArray(error.loc) &&
        typeof error.msg === "string" &&
        ["quantity", "total_price", "logistic_method", "comment"].includes(
          error.loc[1],
        )
      ) {
        fields[error.loc[1] as keyof ProposalErrors] = error.msg;
      }
    }
  }
  const fallback =
    response.status === 401
      ? "Please sign in before performing a proposal action."
      : response.status === 403
        ? "Your account cannot perform this action."
        : response.status === 404
          ? "This listing or proposal is no longer available."
          : response.status === 409
            ? "This proposal conflicts with the current listing or proposal status."
            : response.status === 422
              ? "Please check the proposal details."
              : "The proposal could not be saved. Please try again.";
  return new ProposalRequestError(
    record(body) && typeof body.detail === "string" && response.status < 500
      ? body.detail
      : fallback,
    response.status,
    fields,
  );
}

export async function createProposal(
  input: ProposalInput,
  key: string,
  fetcher: typeof fetch = fetch,
): Promise<Proposal> {
  const response = await fetcher("/api/proposals", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "Idempotency-Key": key },
    body: JSON.stringify(input),
  });
  if (!response.ok) throw await failure(response);
  const proposal = parseProposal(await response.json());
  if (
    proposal.listing_id !== input.listing_id ||
    proposal.quantity !== input.quantity ||
    proposal.total_price !== input.total_price ||
    proposal.logistic_method !== input.logistic_method ||
    proposal.comment !== input.comment ||
    proposal.status !== "pending"
  )
    throw new Error("The API returned a different proposal.");
  return proposal;
}

/** Retain the submission key after network or validation failures; edits start a new request. */
export function createProposalSubmitter(fetcher: typeof fetch = fetch) {
  let pending: { payload: string; key: string } | undefined;
  return async (input: ProposalInput) => {
    const payload = JSON.stringify(input);
    if (!pending || pending.payload !== payload)
      pending = { payload, key: crypto.randomUUID() };
    const attempt = pending;
    const proposal = await createProposal(input, attempt.key, fetcher);
    if (pending === attempt) pending = undefined;
    return proposal;
  };
}

export async function withdrawProposal(
  id: string,
  fetcher: typeof fetch = fetch,
): Promise<Proposal> {
  const response = await fetcher(
    `/api/proposals/${encodeURIComponent(id)}/withdraw`,
    { method: "POST", credentials: "same-origin" },
  );
  if (!response.ok) throw await failure(response);
  const proposal = parseProposal(await response.json());
  if (proposal.id !== id || proposal.status !== "withdrawn")
    throw new Error("The API returned an invalid withdrawal response.");
  return proposal;
}

/**
 * Proposals on one listing, latest change first. The backend decides whose:
 * the seller gets all of them, and a buyer gets only their own.
 */
export async function fetchListingProposals(
  listingId: string,
  limit: number,
  signal?: AbortSignal,
  fetcher: typeof fetch = fetch,
): Promise<ProposalsPage> {
  const query = new URLSearchParams({
    listing: listingId,
    limit: String(limit),
  });
  const response = await fetcher(`/api/proposals?${query}`, {
    credentials: "same-origin",
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw await failure(response);
  const body: unknown = await response.json();
  if (
    !record(body) ||
    !Array.isArray(body.items) ||
    !Number.isSafeInteger(body.total) ||
    (body.total as number) < body.items.length
  ) {
    throw new Error("The API returned an invalid proposal list.");
  }
  const items = body.items.map(parseProposalWithBuyer);
  if (items.some((item) => item.listing_id !== listingId)) {
    throw new Error("The API returned proposals for a different listing.");
  }
  return { items, total: body.total as number };
}

export async function sellerProposalAction(
  id: string,
  action: "accept" | "reject",
  key: string,
  fetcher: typeof fetch = fetch,
): Promise<Proposal> {
  const response = await fetcher(
    `/api/proposals/${encodeURIComponent(id)}/${action}`,
    {
      method: "POST",
      credentials: "same-origin",
      headers: action === "accept" ? { "Idempotency-Key": key } : {},
    },
  );
  if (!response.ok) throw await failure(response);
  const proposal = parseProposal(await response.json());
  if (
    proposal.id !== id ||
    proposal.status !== (action === "accept" ? "accepted" : "rejected")
  )
    throw new Error("The API returned an invalid seller action response.");
  return proposal;
}

/** Keep acceptance keys across network failures; share one submitter per mounted UI. */
export function createSellerProposalSubmitter(fetcher: typeof fetch = fetch) {
  const keys = new Map<string, string>();
  return (id: string, action: "accept" | "reject") => {
    if (!keys.has(id)) keys.set(id, crypto.randomUUID());
    return sellerProposalAction(id, action, keys.get(id)!, fetcher);
  };
}
