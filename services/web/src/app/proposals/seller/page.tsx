import {
  ProposalsPage,
  type ProposalsSearchParams,
} from "@/components/proposals/proposals-page";

export default function SellerProposalsPage({
  searchParams,
}: {
  searchParams: ProposalsSearchParams;
}) {
  return <ProposalsPage side="seller" searchParams={searchParams} />;
}
