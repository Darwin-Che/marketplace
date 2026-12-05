import { Heart, Plus, Search, Store, UserRound } from "lucide-react";
import Link from "next/link";

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-white/95 backdrop-blur-sm">
      <a
        href="#main-content"
        className="fixed -top-20 left-4 z-50 rounded-lg bg-primary px-5 py-3 text-primary-foreground focus:top-3"
      >
        Skip to content
      </a>
      <div className="mx-auto grid w-full max-w-[1280px] grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2 px-5 py-3 sm:px-7 lg:min-h-20 lg:grid-cols-[auto_auto_minmax(180px,1fr)_auto] lg:gap-7 lg:px-10 lg:py-0">
        <Link
          href="/"
          aria-label="Marketplace home"
          className="order-1 inline-flex w-fit items-center gap-2 text-[23px] font-extrabold tracking-[-0.9px] text-primary lg:text-2xl"
        >
          <Store size={23} aria-hidden="true" /> Marketplace
        </Link>

        <nav
          aria-label="Main navigation"
          className="order-4 col-span-2 flex items-center gap-6 lg:order-2 lg:col-span-1 lg:gap-[18px]"
        >
          <Link
            href="/"
            className="inline-flex min-h-10 items-center border-b-2 border-primary text-sm font-bold text-primary lg:min-h-20"
          >
            Browse
          </Link>
          <a
            href="#saved"
            className="inline-flex min-h-10 items-center gap-1.5 border-b-2 border-transparent text-sm font-medium text-muted-foreground hover:text-foreground lg:min-h-20"
          >
            <Heart size={17} aria-hidden="true" /> Saved
          </a>
        </nav>

        <form
          action="/"
          role="search"
          className="order-3 col-span-2 flex h-11 min-w-0 items-center rounded-lg border border-transparent bg-[#f3f5f3] pl-3.5 focus-within:border-ring lg:order-3 lg:col-span-1"
        >
          <input
            type="search"
            name="q"
            aria-label="Search listings"
            placeholder="Search listings"
            className="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
          <button
            type="submit"
            aria-label="Submit search"
            className="grid size-[42px] shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-border hover:text-foreground"
          >
            <Search size={19} aria-hidden="true" />
          </button>
        </form>

        <div className="order-2 flex items-center justify-end gap-1.5 lg:order-4 lg:gap-2.5">
          <a
            href="#sign-in"
            className="inline-flex size-11 items-center justify-center rounded-lg text-sm font-medium hover:bg-muted sm:w-auto sm:gap-2 sm:px-3"
            aria-label="Sign in"
          >
            <UserRound size={19} aria-hidden="true" />
            <span className="hidden sm:inline">Sign in</span>
          </a>
          <a
            href="#post-listing"
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-3.5 text-sm font-semibold text-primary-foreground transition-colors hover:bg-primary/90"
          >
            <Plus size={18} aria-hidden="true" />
            <span className="hidden sm:inline">Post listing</span>
          </a>
        </div>
      </div>
    </header>
  );
}
