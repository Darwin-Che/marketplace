"use client";

import { BadgeCheck, UserRound } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { UserAvatar } from "@/components/auth/user-avatar";
import { goToSignIn, useCurrentUser } from "@/lib/auth/use-current-user";

const joinedFormat = new Intl.DateTimeFormat("en-US", {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/**
 * The signed-in user's own profile. This page needs sign-in: guests are sent
 * to the sign-in page and come back here afterwards.
 */
export function AccountProfile() {
  const state = useCurrentUser();

  useEffect(() => {
    if (state.status === "guest") goToSignIn();
  }, [state.status]);

  if (state.status !== "signed-in") {
    return (
      <p className="mt-8 text-sm text-muted-foreground">
        {state.status === "loading" ? "Loading…" : "Taking you to sign in…"}
      </p>
    );
  }

  const { user } = state;
  return (
    <div className="mt-8 rounded-xl border border-border bg-card p-6 sm:p-8">
      <div className="flex items-center gap-4">
        <UserAvatar user={user} size={64} />
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-xl font-semibold">
            <span className="truncate">{user.name}</span>
            {user.edu_verified && (
              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-accent px-2 py-0.5 text-xs font-medium text-primary">
                <BadgeCheck size={14} aria-hidden="true" /> Verified student
              </span>
            )}
          </p>
          <p className="truncate text-sm text-muted-foreground">{user.email}</p>
        </div>
      </div>
      <dl className="mt-6 grid gap-4 border-t border-border pt-6 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground">Joined</dt>
          <dd className="mt-1 font-medium">
            {joinedFormat.format(new Date(user.created_at))}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Username</dt>
          <dd className="mt-1 font-medium">{user.username}</dd>
        </div>
      </dl>
      <Link
        href={`/users/${encodeURIComponent(user.id)}`}
        className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        <UserRound size={18} aria-hidden="true" /> View my public profile
      </Link>
    </div>
  );
}
