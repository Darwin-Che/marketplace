"use client";

import { useEffect, useState } from "react";
import { ProposalItem } from "@/components/proposals/proposal-item";
import { useCurrentUser } from "@/lib/auth/use-current-user";
import {
  fetchListingProposals,
  type Proposal,
  type ProposalsPage,
} from "@/lib/proposals";

const PAGE_SIZE = 20;
// The most the API returns in one response.
const MAX_ITEMS = 100;

const buttonClass =
  "inline-flex min-h-11 items-center rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

/**
 * Proposals on this listing: all of them for its seller, and their own for a
 * buyer. Guests, and buyers who have made none, do not see the section.
 */
export function ListingProposals({
  listingId,
  sellerId,
}: {
  listingId: string;
  sellerId: string;
}) {
  const state = useCurrentUser();
  if (state.status !== "signed-in") return null;
  return (
    <SignedInProposals
      key={listingId}
      listingId={listingId}
      viewer={state.user.id === sellerId ? "seller" : "buyer"}
    />
  );
}

function SignedInProposals({
  listingId,
  viewer,
}: {
  listingId: string;
  viewer: "buyer" | "seller";
}) {
  const [page, setPage] = useState<
    (ProposalsPage & { loadedAt: number }) | null
  >(null);
  const [failed, setFailed] = useState(false);
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchListingProposals(listingId, limit, controller.signal).then(
      (loaded) => {
        if (controller.signal.aborted) return;
        setPage({ ...loaded, loadedAt: Date.now() });
        setFailed(false);
      },
      () => {
        if (!controller.signal.aborted) setFailed(true);
      },
    );
    return () => controller.abort();
  }, [listingId, limit, refresh]);

  // "Make a proposal" opens a new tab, so reload when the user comes back.
  useEffect(() => {
    function reloadWhenVisible() {
      if (document.visibilityState === "visible") {
        setRefresh((count) => count + 1);
      }
    }
    document.addEventListener("visibilitychange", reloadWhenVisible);
    return () =>
      document.removeEventListener("visibilitychange", reloadWhenVisible);
  }, []);

  function showWithdrawn(withdrawn: Proposal) {
    setPage(
      (current) =>
        current && {
          ...current,
          items: current.items.map((item) =>
            item.id === withdrawn.id ? { ...item, ...withdrawn } : item,
          ),
        },
    );
  }

  if (!page && !failed) return null;
  if (viewer === "buyer" && page?.total === 0) return null;

  return (
    <section aria-labelledby="listing-proposals" className="mt-12">
      <h2 id="listing-proposals" className="text-xl font-bold tracking-tight">
        {viewer === "seller" ? "Proposals" : "Your proposals"}
        {page && page.total > 0 && (
          <span className="ml-2 font-normal text-muted-foreground">
            {page.total}
          </span>
        )}
      </h2>
      {failed && (
        <div role="alert" className="mt-4 text-sm text-muted-foreground">
          <p>Proposals could not be loaded.</p>
          <button
            type="button"
            onClick={() => setRefresh((count) => count + 1)}
            className={`mt-3 ${buttonClass}`}
          >
            Try again
          </button>
        </div>
      )}
      {page?.total === 0 && (
        <p className="mt-4 text-sm text-muted-foreground">No proposals yet.</p>
      )}
      {page && page.items.length > 0 && (
        <ul className="mt-4 grid gap-3">
          {page.items.map((proposal) => (
            <ProposalItem
              key={proposal.id}
              proposal={proposal}
              viewer={viewer}
              loadedAt={page.loadedAt}
              onWithdrawn={showWithdrawn}
            />
          ))}
        </ul>
      )}
      {page && page.items.length < page.total && limit < MAX_ITEMS && (
        <button
          type="button"
          onClick={() => setLimit(limit + PAGE_SIZE)}
          className={`mt-4 ${buttonClass}`}
        >
          Show more
        </button>
      )}
      {page && page.items.length < page.total && limit >= MAX_ITEMS && (
        <p className="mt-4 text-sm text-muted-foreground">
          Showing the latest {page.items.length} of {page.total} proposals.
        </p>
      )}
    </section>
  );
}
