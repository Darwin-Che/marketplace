"use client";

import { Handshake, Package, Search, MessageCircle } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";
import { useUnreadChats } from "@/components/chat/unread-provider";
import { ListingSearchForm } from "@/components/marketplace/listing-search-form";
import { cn } from "@/lib/utils";

const destinations = [
  { href: "/search", label: "Search", icon: Search },
  { href: "/my-listings", label: "My listings", icon: Package },
  {
    href: "/proposals/buyer",
    label: "Proposals",
    icon: Handshake,
    section: "/proposals",
  },
  { href: "/chat-center", label: "Chats", icon: MessageCircle },
];

function NavigationItems({
  mobile,
  pathname,
}: {
  mobile: boolean;
  pathname?: string;
}) {
  const unread = useUnreadChats();
  return (
    <>
      {destinations
        .filter((item) => mobile || item.href !== "/search")
        .map(({ href, label, icon: Icon, section = href }) => {
          const active =
            pathname === section || pathname?.startsWith(`${section}/`);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "rounded-lg font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                mobile
                  ? "flex min-h-16 flex-col items-center justify-center gap-1 px-1 text-[11px]"
                  : "inline-flex min-h-11 shrink-0 items-center gap-1.5 px-3 text-sm",
                active
                  ? "bg-accent text-primary"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              <span className="relative inline-flex">
                <Icon size={mobile ? 21 : 18} aria-hidden="true" />
                {href === "/chat-center" && unread && (
                  <span
                    aria-hidden="true"
                    className="absolute -right-1 -top-1 size-2.5 rounded-full bg-emerald-500 ring-2 ring-background"
                  />
                )}
              </span>
              {href === "/chat-center" && unread && (
                <span className="sr-only">Unread messages. </span>
              )}
              <span>{label}</span>
            </Link>
          );
        })}
    </>
  );
}

function ActiveNavigation({ mobile }: { mobile: boolean }) {
  const pathname = usePathname();
  return <NavigationItems mobile={mobile} pathname={pathname} />;
}

export function SiteNavigation({ mobile = false }: { mobile?: boolean }) {
  return (
    <nav
      aria-label={mobile ? "Mobile navigation" : "Main navigation"}
      className={mobile ? "grid grid-cols-4" : "flex items-center gap-2"}
    >
      {!mobile && <ListingSearchForm header />}
      <Suspense fallback={<NavigationItems mobile={mobile} />}>
        <ActiveNavigation mobile={mobile} />
      </Suspense>
    </nav>
  );
}

export function MobileNavigation() {
  return (
    <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-background/95 px-2 pb-[env(safe-area-inset-bottom)] backdrop-blur-sm lg:hidden">
      <div className="mx-auto max-w-[700px] py-1">
        <SiteNavigation mobile />
      </div>
    </div>
  );
}
