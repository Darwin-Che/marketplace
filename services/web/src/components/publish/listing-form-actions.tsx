"use client";

import { LoaderCircle } from "lucide-react";
import Link from "next/link";
import type { ListingStatus } from "@/lib/api";
import { fieldClass } from "@/components/publish/form-fields";

type Props = {
  editing: boolean;
  status: ListingStatus;
  onStatusChange: (status: ListingStatus) => void;
  submitting: boolean;
  uploading: boolean;
  saved: boolean;
  errorMessage: string;
  canReturnToListings: boolean;
};

export function ListingFormActions({
  editing,
  status,
  onStatusChange,
  submitting,
  uploading,
  saved,
  errorMessage,
  canReturnToListings,
}: Props) {
  const label = editing ? "Save" : "Create";
  const busyLabel = editing ? "Saving…" : "Creating…";

  return (
    <div className="border-t border-border pt-6">
      {editing && (
        <>
          <div className="mb-5">
            <label htmlFor="listing-status" className="text-sm font-semibold">
              Status
            </label>
            <select
              id="listing-status"
              name="status"
              value={status}
              onChange={(event) =>
                onStatusChange(event.target.value as ListingStatus)
              }
              className={fieldClass}
            >
              <option value="available">Available</option>
              <option value="hidden">Hidden</option>
              <option value="sold">Sold</option>
              <option value="archived">Archive</option>
            </select>
          </div>
          {/* Keep feedback space reserved so saving does not shift the page. */}
          <p role="status" className="mb-4 min-h-5 text-sm text-primary">
            {saved ? "Listing saved." : ""}
          </p>
        </>
      )}
      {errorMessage && (
        <p role="alert" className="mb-4 text-sm text-destructive">
          {errorMessage}
        </p>
      )}
      <div
        className={
          editing
            ? "flex flex-wrap items-center gap-3"
            : "flex flex-col-reverse gap-4 sm:flex-row sm:items-center sm:justify-between"
        }
      >
        <button
          type="submit"
          disabled={submitting || uploading}
          className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-7 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-50"
        >
          {submitting && (
            <LoaderCircle
              size={18}
              aria-hidden="true"
              className="animate-spin"
            />
          )}
          {submitting ? busyLabel : label}
        </button>
        {editing ? (
          <Link
            href="/my-listings"
            inert={!canReturnToListings}
            aria-hidden={!canReturnToListings}
            tabIndex={canReturnToListings ? undefined : -1}
            className={`inline-flex min-h-12 items-center justify-center rounded-lg border border-border px-4 text-sm font-semibold hover:bg-secondary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${canReturnToListings ? "" : "invisible"}`}
          >
            Back to My listings
          </Link>
        ) : (
          <label className="inline-flex min-h-11 cursor-pointer items-center gap-3 text-sm">
            <input
              type="checkbox"
              name="hidden"
              checked={status === "hidden"}
              onChange={(event) =>
                onStatusChange(event.target.checked ? "hidden" : "available")
              }
              className="size-5 rounded border-input accent-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            />{" "}
            Create with Hidden status
          </label>
        )}
      </div>
    </div>
  );
}
