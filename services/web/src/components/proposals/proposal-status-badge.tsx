import { PROPOSAL_STATUS_LABELS, type Proposal } from "@/lib/proposals";
import { cn } from "@/lib/utils";

const STATUS_CLASSES: Record<Proposal["status"], string> = {
  pending: "bg-secondary text-secondary-foreground",
  accepted: "bg-primary text-primary-foreground",
  rejected: "bg-destructive/10 text-destructive",
  withdrawn: "bg-muted text-muted-foreground",
  outofstock: "bg-muted text-muted-foreground",
};

export function ProposalStatusBadge({
  status,
}: {
  status: Proposal["status"];
}) {
  return (
    <span
      className={cn(
        "rounded-full px-2.5 py-0.5 text-xs font-medium",
        STATUS_CLASSES[status],
      )}
    >
      {PROPOSAL_STATUS_LABELS[status]}
    </span>
  );
}
