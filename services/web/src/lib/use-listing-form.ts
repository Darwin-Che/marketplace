"use client";

import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent, type SetStateAction } from "react";
import type { EditableListing, Listing } from "@/lib/api";
import { saveListing } from "@/lib/edit-listing";
import {
  createListingSubmitter,
  ListingRequestError,
} from "@/lib/create-listing";
import {
  createEmptyDraft,
  createListingDraft,
  hasListingChanges,
  prepareListing,
  type ListingDraft,
  type DraftErrors,
} from "@/lib/publish-listing";

export function useListingForm(initialListing?: EditableListing) {
  const editing = !!initialListing;
  const router = useRouter();
  const [draft, setDraft] = useState(() =>
    initialListing ? createListingDraft(initialListing) : createEmptyDraft(),
  );
  const [saved, setSaved] = useState(false);
  const [savedListing, setSavedListing] = useState(initialListing);
  const [errors, setErrors] = useState<DraftErrors>({});
  const [submitError, setSubmitError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [created, setCreated] = useState<Listing | null>(null);
  const submitterRef = useRef<ReturnType<typeof createListingSubmitter> | null>(
    null,
  );
  const formRef = useRef<HTMLFormElement>(null);
  const successRef = useRef<HTMLDivElement>(null);
  const canReturnToListings =
    !!savedListing &&
    !submitting &&
    !uploading &&
    !hasListingChanges(draft, savedListing);

  function updateDraft<K extends keyof ListingDraft>(
    field: K,
    value: SetStateAction<ListingDraft[K]>,
  ) {
    setSaved(false);
    setDraft((current) => ({
      ...current,
      [field]: typeof value === "function" ? value(current[field]) : value,
    }));
  }

  function focusInvalidField(fieldErrors: DraftErrors) {
    requestAnimationFrame(() =>
      formRef.current
        ?.querySelector<HTMLElement>(
          fieldErrors.images ? "[data-image-field]" : '[aria-invalid="true"]',
        )
        ?.focus(),
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || uploading) return;
    setSubmitError("");
    setSaved(false);
    const result = prepareListing(draft);
    const validationErrors: DraftErrors = { ...result.errors };
    for (const field of [
      "price",
      "quantity",
      "dropoffDistance",
      "deliveryDistance",
    ] as const) {
      const input = event.currentTarget.elements.namedItem(
        field,
      ) as HTMLInputElement | null;
      if (input?.validity.badInput)
        validationErrors[field] = "Enter a valid number.";
    }
    updateDraft("title", draft.title.trim());
    if (Object.keys(validationErrors).length || !result.data) {
      setErrors(validationErrors);
      focusInvalidField(validationErrors);
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      if (initialListing) {
        const response = await saveListing(initialListing.id, result.data);
        setDraft(createListingDraft(response));
        setSavedListing(response);
        setSaved(true);
        router.refresh();
      } else {
        submitterRef.current ??= createListingSubmitter();
        const status = result.data.status;
        if (status !== "available" && status !== "hidden") {
          throw new ListingRequestError(
            "Choose Available or Hidden when creating a listing.",
            {
              status: "Choose Available or Hidden when creating a listing.",
            },
          );
        }
        const response = await submitterRef.current({ ...result.data, status });
        setCreated(response);
        requestAnimationFrame(() => {
          successRef.current?.focus();
          successRef.current?.scrollIntoView({
            behavior: "smooth",
            block: "start",
          });
        });
      }
    } catch (error) {
      setSubmitError(
        error instanceof ListingRequestError
          ? error.message
          : editing
            ? "Your listing could not be saved. Please try again."
            : "Your listing could not be created. Please try again.",
      );
      if (error instanceof ListingRequestError) {
        setErrors(error.fields);
        focusInvalidField(error.fields);
      }
    } finally {
      setSubmitting(false);
    }
  }

  function reset() {
    submitterRef.current = null;
    setCreated(null);
    setDraft(createEmptyDraft());
    setErrors({});
    setSubmitError("");
    requestAnimationFrame(() =>
      document.getElementById("listing-title")?.focus(),
    );
  }

  return {
    editing,
    draft,
    errors,
    submitting,
    uploading,
    saved,
    created,
    errorMessage:
      submitError ||
      (Object.keys(errors).length
        ? "Please check the highlighted fields."
        : ""),
    canReturnToListings,
    formRef,
    successRef,
    updateDraft,
    submit,
    reset,
    setUploading,
  };
}
