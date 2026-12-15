import { Plus, Store } from "lucide-react";
import Link from "next/link";
import { AccountMenu } from "@/components/auth/account-menu";
import { SiteNavigation } from "@/components/navigation/site-navigation";

export function SiteHeader() {
  return (
    // backdrop-blur gives the header its own layer, so the z-index has to be here:
    // without it, page content such as listing cards covers the account menu.
    <header className="relative z-30 border-b border-border bg-background/95 backdrop-blur-sm">
      {/**
       * The “Skip to content” link is normally offscreen and becomes visible when focused with the keyboard. It targets the layout’s <main id="main-content">, allowing users to bypass the navigation. Links also have visible keyboard-focus outlines, and decorative icons are hidden from screen readers.
       */}
      <a
        href="#main-content"
        className="fixed -top-20 left-4 z-50 rounded-lg bg-primary px-5 py-3 text-primary-foreground focus:top-3"
      >
        Skip to content
      </a>
      <div className="mx-auto flex min-h-16 w-full max-w-[1280px] items-center gap-4 px-4 sm:px-7 lg:min-h-20 lg:gap-5 lg:px-10">
        <Link
          href="/"
          aria-label="Marketplace home"
          className="inline-flex shrink-0 items-center gap-2 text-xl font-extrabold tracking-[-0.9px] text-primary focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring lg:text-2xl"
        >
          <Store size={23} aria-hidden="true" /> Marketplace
        </Link>

        {/**
         * The following className makes the component to be only visible on large screens (desktop)
         */}
        <div className="hidden min-w-0 flex-1 lg:block">
          <SiteNavigation />
        </div>

        <Link
          href="/publish"
          className="ml-auto inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-lg bg-primary px-3 text-sm font-semibold text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:px-4 lg:ml-0"
        >
          <Plus size={18} aria-hidden="true" /> Publish
        </Link>

        <AccountMenu />
      </div>
    </header>
  );
}
