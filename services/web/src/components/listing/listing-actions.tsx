"use client";

import { Flag, MessageCircle, Package, Pencil } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { ReportDialog } from "@/components/listing/report-dialog";
import { goToSignIn, useCurrentUser } from "@/lib/auth/use-current-user";

/**
 * What the viewer can do with this listing. The seller sees a link to manage
 * their listings; everyone else can chat with the seller or report the listing.
 */
export function ListingActions({
  listingId,
  listingTitle,
  sellerId,
}: {
  listingId: string;
  listingTitle: string;
  sellerId: string;
}) {
  const state = useCurrentUser();
  const [reportOpen, setReportOpen] = useState(false);

  if (state.status === "loading") {
    return <div aria-hidden="true" className="mt-6 h-11" />;
  }

  if (state.status === "signed-in" && state.user.id === sellerId) {
    return (
      <div className="mt-6">
        <p className="text-sm text-muted-foreground">This is your listing.</p>
        <div className="mt-3 flex flex-wrap gap-3">
          <Link
            href={`/listings/${encodeURIComponent(listingId)}/edit`}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <Pencil size={18} aria-hidden="true" /> Edit listing
          </Link>
          <Link
            href="/my-listings"
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <Package size={18} aria-hidden="true" /> Manage my listings
          </Link>
        </div>
      </div>
    );
  }

  function openReport() {
    if (state.status === "guest") {
      goToSignIn();
    } else {
      setReportOpen(true);
    }
  }

  return (
    <div className="mt-6">
      <Link
        href={`/proposals/new?listing=${encodeURIComponent(listingId)}`}
        target="_blank"
        rel="noopener noreferrer"
        className="mb-3 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-ring"
      >
        Make a proposal
        <span className="sr-only"> (opens in a new tab)</span>
      </Link>
      <button
        type="button"
        disabled
        aria-describedby="chat-coming-soon"
        className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-60"
      >
        <MessageCircle size={18} aria-hidden="true" /> Chat with seller
      </button>
      <p id="chat-coming-soon" className="mt-2 text-xs text-muted-foreground">
        Chat is coming soon.
      </p>
      <button
        type="button"
        onClick={openReport}
        className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
      >
        <Flag size={16} aria-hidden="true" /> Report this listing
      </button>
      <ReportDialog
        listingId={listingId}
        listingTitle={listingTitle}
        open={reportOpen}
        onOpenChange={setReportOpen}
      />
    </div>
  );
}
