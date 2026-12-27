import { cookies } from "next/headers";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Suspense } from "react";
import { ProposalDetailView } from "@/components/proposals/proposal-detail-view";
import {
  fetchProposalDetail,
  ProposalDetailRequestError,
} from "@/lib/proposal-detail-client";

type Params = Promise<{ id: string }>;

async function ProposalDetail({ params }: { params: Params }) {
  const { id } = await params;
  const href = `/proposals/${encodeURIComponent(id)}`;
  const signInHref = `/signin?next=${encodeURIComponent(href)}`;
  const session = (await cookies()).get("mp_session");
  if (!session) redirect(signInHref);

  let proposal;
  try {
    proposal = await fetchProposalDetail(
      process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api",
      id,
      `${session.name}=${session.value}`,
    );
  } catch (error) {
    const status =
      error instanceof ProposalDetailRequestError ? error.status : undefined;
    if (status === 401) redirect(signInHref);
    return (
      <div role="alert" className="text-muted-foreground">
        <p>
          {status === 403
            ? "Your account cannot access proposals."
            : "This proposal could not be loaded. Please try again."}
        </p>
        <Link
          href={href}
          className="mt-3 inline-block font-medium text-primary"
        >
          Try again
        </Link>
      </div>
    );
  }
  if (!proposal) notFound();

  return (
    <>
      <Link
        href={`/proposals/${proposal.viewer}`}
        className="mb-5 inline-block text-sm font-medium text-primary"
      >
        Back to proposals
      </Link>
      <h1 className="mb-6 text-2xl font-bold tracking-tight sm:text-3xl">
        {proposal.viewer === "seller"
          ? `Proposal from ${proposal.buyer.name}`
          : "Your proposal"}
      </h1>
      <ProposalDetailView key={proposal.id} initial={proposal} />
    </>
  );
}

export default function ProposalDetailPage({ params }: { params: Params }) {
  return (
    <div className="mx-auto max-w-2xl">
      <Suspense
        fallback={
          <p role="status" className="text-muted-foreground">
            Loading proposal…
          </p>
        }
      >
        <ProposalDetail params={params} />
      </Suspense>
    </div>
  );
}
