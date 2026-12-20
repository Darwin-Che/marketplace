import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { UserAvatar } from "@/components/auth/user-avatar";
import type { User } from "@/lib/api";

/** Who is selling. The whole card links to the seller's public profile. */
export function SellerCard({ seller }: { seller: User }) {
  return (
    <Link
      href={`/users/${encodeURIComponent(seller.id)}`}
      className="mt-6 flex items-center gap-3 rounded-xl border border-border bg-card p-3 transition-colors hover:border-ring/50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <UserAvatar user={{ name: seller.name, avatar_url: null }} size={44} />
      <span className="min-w-0 flex-1">
        <span className="block text-xs text-muted-foreground">Seller</span>
        <span className="block truncate font-semibold">{seller.name}</span>
      </span>
      <ChevronRight
        size={18}
        aria-hidden="true"
        className="shrink-0 text-muted-foreground"
      />
    </Link>
  );
}
