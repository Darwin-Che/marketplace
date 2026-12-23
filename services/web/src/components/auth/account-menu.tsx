"use client";

import { ChevronDown, LogIn, LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { UserAvatar } from "@/components/auth/user-avatar";
import { signOut } from "@/lib/auth/client";
import { goToSignIn, useCurrentUser } from "@/lib/auth/use-current-user";

/**
 * Right side of the top bar: "Sign in" for guests, an avatar menu for users.
 * It asks the backend who is signed in after the page loads.
 */
export function AccountMenu() {
  const state = useCurrentUser();
  const [signingOut, setSigningOut] = useState(false);
  const menuRef = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    function handlePointerDown(event: PointerEvent) {
      const menu = menuRef.current;
      if (
        menu?.open &&
        event.target instanceof Node &&
        !menu.contains(event.target)
      ) {
        menu.open = false;
      }
    }

    document.addEventListener("pointerdown", handlePointerDown, true);
    return () =>
      document.removeEventListener("pointerdown", handlePointerDown, true);
  }, []);

  async function handleSignOut() {
    setSigningOut(true);
    try {
      await signOut();
    } finally {
      window.location.assign("/");
    }
  }

  if (state.status === "loading") {
    return <span aria-hidden="true" className="size-11 shrink-0" />;
  }

  if (state.status === "guest") {
    return (
      <button
        type="button"
        onClick={goToSignIn}
        className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-lg border border-border px-3 text-sm font-semibold transition-colors hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:px-4"
      >
        <LogIn size={18} aria-hidden="true" />
        {/* Small screens show the icon only, so the top bar does not overflow. */}
        <span className="sr-only sm:not-sr-only">Sign in</span>
      </button>
    );
  }

  const { user } = state;
  return (
    <details ref={menuRef} className="group relative shrink-0">
      <summary
        aria-label={`Account menu for ${user.name}`}
        className="flex min-h-11 cursor-pointer list-none items-center gap-1.5 rounded-lg px-1.5 hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring [&::-webkit-details-marker]:hidden"
      >
        <UserAvatar user={user} size={32} />
        <ChevronDown
          size={16}
          aria-hidden="true"
          className="hidden text-muted-foreground transition-transform group-open:rotate-180 sm:block"
        />
      </summary>
      <div className="absolute right-0 z-40 mt-2 w-64 rounded-xl border border-border bg-background p-2 shadow-lg">
        <div className="px-3 py-2">
          <p className="truncate font-semibold">{user.name}</p>
          <p className="truncate text-sm text-muted-foreground">{user.email}</p>
        </div>
        <Link
          href="/account"
          onClick={(event) =>
            event.currentTarget.closest("details")?.removeAttribute("open")
          }
          className="flex min-h-11 items-center gap-2 rounded-lg px-3 text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
        >
          <UserRound size={18} aria-hidden="true" /> My account
        </Link>
        <button
          type="button"
          onClick={handleSignOut}
          disabled={signingOut}
          className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-60"
        >
          <LogOut size={18} aria-hidden="true" />
          {signingOut ? "Signing out…" : "Sign out"}
        </button>
      </div>
    </details>
  );
}
