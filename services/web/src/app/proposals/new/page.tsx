import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ProposalForm } from "@/components/proposals/proposal-form";
import { getListing } from "@/lib/listings";

async function ProposalContent({
  searchParams,
}: {
  searchParams: Promise<{ listing?: string | string[] }>;
}) {
  const { listing: id } = await searchParams;
  if (typeof id !== "string")
    return (
      <p>
        Select an item first.{" "}
        <Link href="/" className="text-primary underline">
          Browse listings
        </Link>
      </p>
    );
  const listing = await getListing(id);
  if (!listing || listing.status !== "available") notFound();
  return (
    <>
      <Link
        href={`/listings/${encodeURIComponent(listing.id)}`}
        className="mb-5 inline-flex min-h-11 items-center font-semibold text-primary underline"
      >
        {listing.title}
      </Link>
      <ProposalForm listing={listing} />
    </>
  );
}

export default function NewProposalPage({
  searchParams,
}: {
  searchParams: Promise<{ listing?: string | string[] }>;
}) {
  return (
    <section className="mx-auto max-w-2xl">
      <h1 className="mb-6 text-3xl font-bold">Make a proposal</h1>
      <Suspense fallback={<p role="status">Loading item…</p>}>
        <ProposalContent searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
