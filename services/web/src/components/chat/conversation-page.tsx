"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { ChatBody } from "@/components/listing/seller-chat";
import { UserAvatar } from "@/components/auth/user-avatar";
import { fetchCurrentUser } from "@/lib/auth/client";
import { goToSignIn } from "@/lib/auth/use-current-user";
import {
  fetchConversations,
  ConversationRequestError,
  type ConversationSummary,
} from "@/lib/conversations-client";

export function ConversationPage({
  conversationId,
}: {
  conversationId: string;
}) {
  const [chat, setChat] = useState<ConversationSummary | null>(null);
  const [userId, setUserId] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const user = await fetchCurrentUser();
        if (!active) return;
        if (!user) {
          goToSignIn();
          return;
        }
        const chats = await fetchConversations();
        if (!active) return;
        const found = chats.find((item) => item.id === conversationId);
        if (!found) {
          setError("Conversation not found or unavailable.");
          return;
        }
        setChat(found);
        setUserId(user.id);
        setError("");
      } catch (e) {
        if (!active) return;
        if (e instanceof ConversationRequestError && e.status === 401)
          goToSignIn();
        else setError("Couldn’t load this conversation. Please try again.");
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [conversationId, attempt]);
  return (
    <section aria-label="Chat" className="mx-auto max-w-3xl">
      <Link
        href="/chat-center"
        className="mb-4 inline-flex min-h-11 items-center gap-2 text-sm font-medium text-primary"
      >
        <ArrowLeft size={17} />
        All chats
      </Link>
      {error ? (
        <div role="alert">
          <p>{error}</p>
          <button
            onClick={() => setAttempt((a) => a + 1)}
            className="mt-3 min-h-11 font-semibold text-primary"
          >
            Try again
          </button>
        </div>
      ) : !chat ? (
        <p role="status">Loading conversation…</p>
      ) : (
        <div className="flex h-[calc(100dvh-17rem)] min-h-[360px] flex-col overflow-hidden rounded-2xl border border-border bg-background lg:h-[calc(100dvh-14rem)]">
          <header className="flex shrink-0 items-center gap-3 border-b border-border px-5 py-4">
            <UserAvatar user={chat.other_user} size={42} />
            <div className="min-w-0">
              <h1 className="truncate font-semibold">
                {chat.other_user.name || chat.other_user.username}
              </h1>
              <p className="text-xs text-muted-foreground">Marketplace Chat</p>
            </div>
          </header>
          <ChatBody
            conversationId={conversationId}
            userId={userId}
            sellerName={chat.other_user.name || chat.other_user.username}
            listingTitle={chat.listing?.title}
            listingImage={chat.listing?.cover_image}
            listingPrice={chat.listing?.price}
          />
        </div>
      )}
    </section>
  );
}
