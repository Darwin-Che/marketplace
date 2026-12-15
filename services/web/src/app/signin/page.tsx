import type { Metadata } from "next";
import { SignInPanel } from "@/components/auth/sign-in-panel";

export const metadata: Metadata = {
  title: "Sign in · Marketplace",
};

export default function SignInPage() {
  return (
    <section aria-labelledby="signin-title" className="mx-auto max-w-md">
      <h1
        id="signin-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Sign in
      </h1>
      <p className="mt-2 text-sm text-muted-foreground sm:text-base">
        Sign in to publish listings and chat with sellers.
      </p>
      <SignInPanel />
    </section>
  );
}
