"use client";

import { useState, type FormEvent } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { goToSignIn } from "@/lib/auth/use-current-user";
import {
  REPORT_NOTE_MAX_LENGTH,
  REPORT_REASONS,
  type ReportReason,
} from "@/lib/listing/format";
import { reportListing, type ReportOutcome } from "@/lib/reports/client";

const MESSAGES: Record<Exclude<ReportOutcome, "not-signed-in">, string> = {
  created: "Thanks. Our team will review this listing.",
  "already-reported": "You’ve already reported this listing.",
  "listing-unavailable": "This listing is no longer available.",
  "own-listing": "You can’t report your own listing.",
};

function ReportForm({
  listingId,
  onClose,
}: {
  listingId: string;
  onClose: () => void;
}) {
  const [reason, setReason] = useState<ReportReason | "">("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reason) {
      setError("Choose a reason first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const outcome = await reportListing(listingId, reason, note);
      if (outcome === "not-signed-in") {
        goToSignIn();
        return;
      }
      setResult(MESSAGES[outcome]);
    } catch {
      setError("Couldn’t send the report. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    return (
      <div>
        <p role="status">{result}</p>
        <button
          type="button"
          onClick={onClose}
          className="mt-4 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Done
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="grid gap-4">
      <div className="grid gap-2">
        <Label htmlFor="report-reason">Reason</Label>
        <select
          id="report-reason"
          value={reason}
          onChange={(event) => {
            setReason(event.target.value as ReportReason | "");
            setError(null);
          }}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "report-error" : undefined}
          className="h-11 w-full rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive"
        >
          <option value="">Choose a reason</option>
          {REPORT_REASONS.map(({ value, label }) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div className="grid gap-2">
        <Label htmlFor="report-note">Details (optional)</Label>
        <Textarea
          id="report-note"
          value={note}
          onChange={(event) => setNote(event.target.value)}
          maxLength={REPORT_NOTE_MAX_LENGTH}
          rows={3}
          placeholder="What’s wrong with this listing?"
        />
        <p className="text-right text-xs text-muted-foreground">
          {note.length}/{REPORT_NOTE_MAX_LENGTH}
        </p>
      </div>
      {error && (
        <p id="report-error" role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        className="inline-flex min-h-11 items-center justify-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:opacity-60"
      >
        {busy ? "Sending…" : "Send report"}
      </button>
    </form>
  );
}

export function ReportDialog({
  listingId,
  listingTitle,
  open,
  onOpenChange,
}: {
  listingId: string;
  listingTitle: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="pr-8">Report this listing</DialogTitle>
          <DialogDescription className="[overflow-wrap:anywhere]">
            {listingTitle}
          </DialogDescription>
        </DialogHeader>
        {/* The form is created each time the dialog opens, so it starts empty. */}
        <ReportForm listingId={listingId} onClose={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}
