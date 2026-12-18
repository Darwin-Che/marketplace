"use client";

import Script from "next/script";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  AuthRequestError,
  fetchAuthConfig,
  signInAsSeedUser,
  signInForDevelopment,
  signInWithGoogle,
  type AuthConfig,
} from "@/lib/auth/client";
import { safeNextPath } from "@/lib/auth/redirect";

/** The small part of Google Identity Services that this page uses. */
type GoogleCredentialResponse = { credential: string };
type GoogleIdentity = {
  accounts: {
    id: {
      initialize(options: {
        client_id: string;
        callback: (response: GoogleCredentialResponse) => void;
      }): void;
      renderButton(parent: HTMLElement, options: Record<string, unknown>): void;
    };
  };
};

declare global {
  interface Window {
    google?: GoogleIdentity;
  }
}

function messageFor(error: unknown): string {
  if (error instanceof AuthRequestError) {
    if (error.status === 403) return "This account has been suspended.";
    if (error.status === 503) {
      return "Sign-in isn’t available right now. Please try again later.";
    }
  }
  return "Sign-in failed. Please try again.";
}

function goToNextPage() {
  const next = new URLSearchParams(window.location.search).get("next");
  window.location.assign(safeNextPath(next));
}

export function SignInPanel() {
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [configFailed, setConfigFailed] = useState(false);
  const [googleReady, setGoogleReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const googleButton = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchAuthConfig()
      .then(setConfig)
      .catch(() => setConfigFailed(true));
  }, []);

  // Draw Google's own button once its script has loaded.
  useEffect(() => {
    const clientId = config?.google_client_id;
    const container = googleButton.current;
    if (!clientId || !googleReady || !container || !window.google) return;

    async function handleCredential({ credential }: GoogleCredentialResponse) {
      setBusy(true);
      setError(null);
      try {
        await signInWithGoogle(credential);
        goToNextPage();
      } catch (caught) {
        setError(messageFor(caught));
        setBusy(false);
      }
    }

    window.google.accounts.id.initialize({
      client_id: clientId,
      callback: (response) => void handleCredential(response),
    });
    window.google.accounts.id.renderButton(container, {
      theme: "outline",
      size: "large",
      text: "continue_with",
      shape: "pill",
      width: 300,
    });
  }, [config, googleReady]);

  async function handleDevSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await signInForDevelopment(
        String(form.get("email") ?? ""),
        String(form.get("name") ?? ""),
      );
      goToNextPage();
    } catch (caught) {
      setError(messageFor(caught));
      setBusy(false);
    }
  }

  if (configFailed) {
    return (
      <p role="alert" className="mt-8 text-sm text-destructive">
        Couldn’t reach the server. Please refresh the page and try again.
      </p>
    );
  }

  if (!config) {
    return <p className="mt-8 text-sm text-muted-foreground">Loading…</p>;
  }

  const nothingConfigured =
    !config.google_client_id &&
    !config.dev_login_enabled &&
    !config.seed_login_enabled;

  async function handleSeedSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await signInAsSeedUser(
        String(form.get("username") ?? ""),
        String(form.get("passcode") ?? ""),
      );
      goToNextPage();
    } catch (caught) {
      setError(
        caught instanceof AuthRequestError && caught.status === 401
          ? "Invalid username or passcode."
          : messageFor(caught),
      );
      setBusy(false);
    }
  }

  return (
    <div className="mt-8 rounded-xl border border-border bg-card p-6 sm:p-8">
      {config.google_client_id && (
        <>
          <Script
            src="https://accounts.google.com/gsi/client"
            strategy="afterInteractive"
            onReady={() => setGoogleReady(true)}
          />
          <div ref={googleButton} className="flex min-h-11 justify-center" />
          <p className="mt-3 text-center text-xs text-muted-foreground">
            New here? Signing in with Google creates your account.
          </p>
        </>
      )}

      {config.dev_login_enabled && (
        <form
          onSubmit={handleDevSignIn}
          className={config.google_client_id ? "mt-6 border-t pt-6" : ""}
        >
          <p className="text-sm font-semibold">Local development sign-in</p>
          <p className="mt-1 text-xs text-muted-foreground">
            Only for testing on your own computer. Any email works, no password.
          </p>
          <div className="mt-4 grid gap-2">
            <Label htmlFor="dev-email">Email</Label>
            <Input
              id="dev-email"
              name="email"
              type="email"
              required
              defaultValue="student@nyu.edu"
            />
          </div>
          <div className="mt-3 grid gap-2">
            <Label htmlFor="dev-name">Name (optional)</Label>
            <Input id="dev-name" name="name" maxLength={80} />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="mt-5 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:opacity-60"
          >
            {busy ? "Signing in…" : "Continue"}
          </button>
        </form>
      )}

      {config.seed_login_enabled && (
        <form
          onSubmit={handleSeedSignIn}
          className={
            config.google_client_id || config.dev_login_enabled
              ? "mt-6 border-t pt-6"
              : ""
          }
        >
          <p className="text-sm font-semibold">Demo account sign-in</p>
          <div className="mt-4 grid gap-2">
            <Label htmlFor="seed-username">Username</Label>
            <Input
              id="seed-username"
              name="username"
              autoComplete="username"
              maxLength={254}
              required
            />
          </div>
          <div className="mt-3 grid gap-2">
            <Label htmlFor="seed-passcode">Passcode</Label>
            <Input
              id="seed-passcode"
              name="passcode"
              type="password"
              autoComplete="current-password"
              maxLength={254}
              required
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="mt-5 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:opacity-60"
          >
            {busy ? "Signing in…" : "Continue"}
          </button>
        </form>
      )}

      {nothingConfigured && (
        <p className="text-sm text-muted-foreground">
          Sign-in isn’t set up on this server yet.
        </p>
      )}

      {error && (
        <p role="alert" className="mt-4 text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
