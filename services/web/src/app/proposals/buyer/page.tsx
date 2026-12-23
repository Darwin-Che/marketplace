import {
  ProposalsPage,
  type ProposalsSearchParams,
} from "@/components/proposals/proposals-page";

export default function BuyerProposalsPage({
  searchParams,
}: {
  searchParams: ProposalsSearchParams;
}) {
  return <ProposalsPage side="buyer" searchParams={searchParams} />;
}
