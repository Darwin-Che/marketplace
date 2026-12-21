"use client";

import { Flag, MessageCircle, Package, Pencil } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { SellerChat } from "@/components/listing/seller-chat";
import { ReportDialog } from "@/components/listing/report-dialog";
import { goToSignIn, useCurrentUser } from "@/lib/auth/use-current-user";
import {
  ConversationRequestError,
  startConversation,
} from "@/lib/conversations-client";

/**
 * What the viewer can do with this listing. The seller sees a link to manage
 * their listings; everyone else can chat with the seller or report the listing.
 */
export function ListingActions({
  listingId,
  listingTitle,
  sellerId,
  sellerName,
  listingImage,
  listingPrice,
}: {
  listingId: string;
  listingTitle: string;
  sellerId: string;
  sellerName: string;
  listingImage: string;
  listingPrice: number;
}) {
  const state = useCurrentUser();
  const [reportOpen, setReportOpen] = useState(false);
  const [chatBusy, setChatBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [chatError, setChatError] = useState("");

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

  async function openChat() {
    if (state.status !== "signed-in") {
      goToSignIn();
      return;
    }
    if (chatBusy) return;
    setChatBusy(true);
    setChatError("");

    try {
      const conversation = await startConversation(listingId);
      setConversationId(conversation.id);
      setChatOpen(true);
    } catch (error) {
      if (error instanceof ConversationRequestError && error.status === 401) {
        goToSignIn();
        return;
      }
      setChatError(
        error instanceof ConversationRequestError
          ? error.message
          : "Could not start a conversation. Please try again.",
      );
    } finally {
      setChatBusy(false);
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
        disabled={chatBusy}
        onClick={openChat}
        className="inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-60"
      >
        <MessageCircle size={18} aria-hidden="true" />
        {chatBusy ? "Starting conversation…" : "Chat with seller"}
      </button>
      {conversationId && state.status === "signed-in" && (
        <SellerChat
          conversationId={conversationId}
          userId={state.user.id}
          sellerName={sellerName}
          listingTitle={listingTitle}
          listingImage={listingImage}
          listingPrice={listingPrice}
          open={chatOpen}
          onOpenChange={setChatOpen}
        />
      )}
      {chatError && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {chatError}
        </p>
      )}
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
