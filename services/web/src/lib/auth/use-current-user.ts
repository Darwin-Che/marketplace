"use client";

import { useEffect, useState } from "react";
import { fetchCurrentUser, type CurrentUser } from "@/lib/auth/client";

export type CurrentUserState =
  | { status: "loading" }
  | { status: "guest" }
  | { status: "signed-in"; user: CurrentUser };

let currentUserRequest: Promise<CurrentUser | null> | null = null;

/**
 * One request per page load, shared by every component that asks. Signing in
 * and out reload the page, so the answer cannot go stale in between.
 */
function loadCurrentUser(): Promise<CurrentUser | null> {
  currentUserRequest ??= fetchCurrentUser().catch(() => null);
  return currentUserRequest;
}

/** Asks the backend who is signed in, after the page loads. */
export function useCurrentUser(): CurrentUserState {
  const [state, setState] = useState<CurrentUserState>({ status: "loading" });

  useEffect(() => {
    let active = true;
    void loadCurrentUser().then((user) => {
      if (!active) return;
      setState(user ? { status: "signed-in", user } : { status: "guest" });
    });
    return () => {
      active = false;
    };
  }, []);

  return state;
}

/** Sends a guest to the sign-in page, then back to the page they were on. */
export function goToSignIn() {
  const next = `${window.location.pathname}${window.location.search}`;
  window.location.assign(`/signin?next=${encodeURIComponent(next)}`);
}
