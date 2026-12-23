import { cookies } from "next/headers";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { ProposalGroupCard } from "@/components/proposals/proposal-group-card";
import {
  fetchProposalGroups,
  ProposalGroupsRequestError,
  type ProposalSide,
} from "@/lib/proposal-groups-client";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 20;

export type ProposalsSearchParams = Promise<{ page?: string | string[] }>;

const SIDES: Record<
  ProposalSide,
  { tab: string; intro: string; empty: string; action: string; href: string }
> = {
  buyer: {
    tab: "Buying",
    intro: "Proposals you made, latest change first.",
    empty: "You haven’t made any proposals yet.",
    action: "Browse listings",
    href: "/",
  },
  seller: {
    tab: "Selling",
    intro: "Proposals on your listings, latest change first.",
    empty: "Nobody has made a proposal on your listings yet.",
    action: "View my listings",
    href: "/my-listings",
  },
};

const linkClass =
  "rounded font-medium text-primary focus-visible:outline-2 focus-visible:outline-ring";

function pageHref(side: ProposalSide, page: number) {
  return page === 1 ? `/proposals/${side}` : `/proposals/${side}?page=${page}`;
}

async function loadGroups(side: ProposalSide, cookie: string, page: number) {
  const groups = await fetchProposalGroups(
    process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api",
    side,
    cookie,
    { limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE },
  );
  return { ...groups, loadedAt: Date.now() };
}

async function ProposalGroups({
  side,
  searchParams,
}: {
  side: ProposalSide;
  searchParams: ProposalsSearchParams;
}) {
  const params = await searchParams;
  const rawPage = Array.isArray(params.page) ? params.page[0] : params.page;
  const parsedPage = Number(rawPage ?? 1);
  const pageNumber =
    Number.isSafeInteger(parsedPage) &&
    parsedPage >= 1 &&
    Number.isSafeInteger((parsedPage - 1) * PAGE_SIZE)
      ? parsedPage
      : 1;
  const href = pageHref(side, pageNumber);
  const signInHref = `/signin?next=${encodeURIComponent(href)}`;
  const session = (await cookies()).get("mp_session");
  if (!session) redirect(signInHref);

  let page;
  try {
    page = await loadGroups(
      side,
      `${session.name}=${session.value}`,
      pageNumber,
    );
  } catch (error) {
    const status =
      error instanceof ProposalGroupsRequestError ? error.status : undefined;
    if (status === 401) redirect(signInHref);
    return (
      <div role="alert" className="text-muted-foreground">
        <p>
          {status === 403
            ? "Your account cannot access proposals."
            : "Your proposals could not be loaded. Please try again."}
        </p>
        <Link href={href} className={cn("mt-3 inline-block", linkClass)}>
          Try again
        </Link>
      </div>
    );
  }

  const { empty, action, href: actionHref } = SIDES[side];
  const hasNext = page.offset + page.limit < page.total;
  return (
    <>
      {page.items.length ? (
        <div className="grid gap-5">
          {page.items.map((group) => (
            <ProposalGroupCard
              key={group.listing.id}
              group={group}
              side={side}
              loadedAt={page.loadedAt}
            />
          ))}
        </div>
      ) : (
        <div role="status" className="text-muted-foreground">
          <p>{page.total ? "No proposals on this page." : empty}</p>
          <Link
            href={actionHref}
            className={cn("mt-3 inline-block", linkClass)}
          >
            {action}
          </Link>
        </div>
      )}
      {(pageNumber > 1 || hasNext) && (
        <nav
          aria-label="Proposals pagination"
          className="mt-7 flex justify-end gap-4 text-sm"
        >
          {pageNumber > 1 && (
            <Link
              href={pageHref(side, pageNumber - 1)}
              className={cn("px-2 py-3", linkClass)}
            >
              Previous
            </Link>
          )}
          {hasNext && (
            <Link
              href={pageHref(side, pageNumber + 1)}
              className={cn("px-2 py-3", linkClass)}
            >
              Next
            </Link>
          )}
        </nav>
      )}
    </>
  );
}

/** Shared by /proposals/buyer and /proposals/seller. */
export function ProposalsPage({
  side,
  searchParams,
}: {
  side: ProposalSide;
  searchParams: ProposalsSearchParams;
}) {
  return (
    <section aria-labelledby="proposals-title" className="mx-auto max-w-3xl">
      <h1
        id="proposals-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Proposals
      </h1>
      <nav
        aria-label="Buying or selling"
        className="mt-5 flex gap-2 border-b border-border"
      >
        {(["buyer", "seller"] as const).map((option) => (
          <Link
            key={option}
            href={pageHref(option, 1)}
            aria-current={option === side ? "page" : undefined}
            className={cn(
              "-mb-px inline-flex min-h-11 items-center border-b-2 px-4 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-ring",
              option === side
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {SIDES[option].tab}
          </Link>
        ))}
      </nav>
      <p className="mb-6 mt-4 text-muted-foreground">{SIDES[side].intro}</p>
      <Suspense
        fallback={
          <p role="status" className="text-muted-foreground">
            Loading proposals…
          </p>
        }
      >
        <ProposalGroups side={side} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
