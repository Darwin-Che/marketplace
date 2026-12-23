"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight, MessageCircle } from "lucide-react";
import { UserAvatar } from "@/components/auth/user-avatar";
import { fetchCurrentUser } from "@/lib/auth/client";
import { goToSignIn } from "@/lib/auth/use-current-user";
import {
  ConversationRequestError,
  fetchConversations,
  type ConversationSummary,
} from "@/lib/conversations-client";

export function ChatCenter() {
  const [chats, setChats] = useState<ConversationSummary[]>([]);
  const [userId, setUserId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      let repeat = true;
      try {
        const user = await fetchCurrentUser();
        if (!active) return;
        if (!user) {
          repeat = false;
          goToSignIn();
          return;
        }
        const result = await fetchConversations();
        if (!active) return;
        setUserId(user.id);
        setChats(result);
        setError("");
      } catch (e) {
        if (!active) return;
        if (e instanceof ConversationRequestError && e.status === 401) {
          repeat = false;
          goToSignIn();
          return;
        }
        setError("Your chats couldn’t be refreshed. Please try again.");
      } finally {
        if (active) {
          setLoading(false);
          if (repeat) timer = setTimeout(refresh, 10000);
        }
      }
    }
    void refresh();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [attempt]);

  return (
    <section aria-labelledby="chat-center-title" className="mx-auto max-w-3xl">
      <div className="mb-8 flex items-center gap-4">
        <span className="flex size-12 items-center justify-center rounded-2xl bg-accent text-primary">
          <MessageCircle size={24} aria-hidden="true" />
        </span>
        <div>
          <h1
            id="chat-center-title"
            className="text-2xl font-bold tracking-tight sm:text-3xl"
          >
            Chat center
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Your conversations, all in one place.
          </p>
        </div>
      </div>
      {error && (
        <div
          role="alert"
          className="mb-5 rounded-xl border border-border p-4 text-sm"
        >
          <p>{error}</p>
          <button
            type="button"
            onClick={() => setAttempt((a) => a + 1)}
            className="mt-2 min-h-11 font-semibold text-primary"
          >
            Try again
          </button>
        </div>
      )}
      {loading ? (
        <p role="status" className="py-12 text-center text-muted-foreground">
          Loading your chats…
        </p>
      ) : !chats.length && !error ? (
        <div className="rounded-2xl border border-dashed border-border px-6 py-16 text-center">
          <MessageCircle
            className="mx-auto mb-4 text-muted-foreground"
            size={32}
          />
          <h2 className="font-semibold">No conversations yet</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Find something you like and choose Chat with seller.
          </p>
          <Link
            href="/"
            className="mt-5 inline-flex min-h-11 items-center rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground"
          >
            Explore listings
          </Link>
        </div>
      ) : (
        <ul aria-label="Chat list" className="space-y-3">
          {chats.map((chat) => (
            <li key={chat.id}>
              <Link
                href={`/chats/${encodeURIComponent(chat.id)}`}
                className="flex w-full items-center gap-4 rounded-2xl border border-border bg-background p-4 text-left transition-colors hover:bg-muted/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:gap-5 sm:p-5"
              >
                <UserAvatar user={chat.other_user} size={60} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-3">
                    <span className="truncate font-semibold">
                      {chat.other_user.name || chat.other_user.username}
                    </span>
                    <time
                      dateTime={chat.latest_message?.sent_at ?? chat.created_at}
                      title={new Date(
                        chat.latest_message?.sent_at ?? chat.created_at,
                      ).toLocaleString()}
                      className="shrink-0 text-xs text-muted-foreground"
                    >
                      {new Date(
                        chat.latest_message?.sent_at ?? chat.created_at,
                      ).toLocaleString([], {
                        month: "short",
                        day: "numeric",
                        hour: "numeric",
                        minute: "2-digit",
                      })}
                    </time>
                  </div>
                  <div className="mt-2 flex items-center gap-3">
                    <p
                      className={`min-w-0 flex-1 truncate text-sm ${chat.has_unread ? "font-semibold text-foreground" : "text-muted-foreground"}`}
                    >
                      {chat.latest_message
                        ? `${chat.latest_message.sender_id === userId ? "You: " : ""}${chat.latest_message.body}`
                        : "No messages yet. Say hello!"}
                    </p>
                    {chat.has_unread && (
                      <span
                        className="size-2.5 shrink-0 rounded-full bg-primary"
                        role="img"
                        aria-label="Unread messages"
                      />
                    )}
                  </div>
                </div>
                <ChevronRight
                  size={18}
                  className="hidden shrink-0 text-muted-foreground sm:block"
                  aria-hidden="true"
                />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
