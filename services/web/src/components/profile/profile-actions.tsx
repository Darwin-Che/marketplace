"use client";

import { MessageCircle, Package } from "lucide-react";
import Link from "next/link";
import { useCurrentUser } from "@/lib/auth/use-current-user";

/**
 * The owner sees a note that this is their own profile and a link to manage
 * listings; everyone else sees the chat button.
 */
export function ProfileActions({ userId }: { userId: string }) {
  const state = useCurrentUser();

  if (state.status === "loading") {
    return <div aria-hidden="true" className="mt-6 h-11" />;
  }

  if (state.status === "signed-in" && state.user.id === userId) {
    return (
      <div className="mt-6 rounded-xl border border-border bg-card p-4">
        <p className="font-semibold">Your profile</p>
        <p className="mt-1 text-sm text-muted-foreground">
          This is how other people on Marketplace see you.
        </p>
        <Link
          href="/my-listings"
          className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          <Package size={18} aria-hidden="true" /> Manage my listings
        </Link>
      </div>
    );
  }

  return (
    <div className="mt-6">
      <button
        type="button"
        disabled
        aria-describedby="profile-chat-coming-soon"
        className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground disabled:opacity-60"
      >
        <MessageCircle size={18} aria-hidden="true" /> Chat
      </button>
      <p
        id="profile-chat-coming-soon"
        className="mt-2 text-xs text-muted-foreground"
      >
        Chat is coming soon.
      </p>
    </div>
  );
}
