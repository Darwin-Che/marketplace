"use client";

import { LoaderCircle } from "lucide-react";
import { useRef, useState, type FormEvent, type SetStateAction } from "react";
import type { Listing } from "@/lib/api";
import { ListingDetailsFields } from "@/components/publish/listing-details-fields";
import { PriceQuantityFields } from "@/components/publish/price-quantity-fields";
import { ListingCreatedPreview } from "@/components/publish/listing-created-preview";
import { ListingImages } from "@/components/publish/listing-images";
import { LogisticsFields } from "@/components/publish/logistics-fields";
import { RegionPicker } from "@/components/publish/region-picker";
import {
  createListingSubmitter,
  ListingRequestError,
} from "@/lib/create-listing";
import {
  createEmptyDraft,
  prepareListing,
  type ListingDraft,
  type DraftErrors,
} from "@/lib/publish-listing";

export function PublishForm() {
  const [draft, setDraft] = useState(createEmptyDraft);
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

  function updateDraft<K extends keyof ListingDraft>(
    field: K,
    value: SetStateAction<ListingDraft[K]>,
  ) {
    setDraft((current) => ({
      ...current,
      [field]: typeof value === "function" ? value(current[field]) : value,
    }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || uploading) return;
    setSubmitError("");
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
      requestAnimationFrame(() =>
        formRef.current
          ?.querySelector<HTMLElement>(
            validationErrors.images
              ? "[data-image-field]"
              : '[aria-invalid="true"]',
          )
          ?.focus(),
      );
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      submitterRef.current ??= createListingSubmitter();
      const response = await submitterRef.current(result.data);
      setCreated(response);
      requestAnimationFrame(() => {
        successRef.current?.focus();
        successRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      });
    } catch (error) {
      setSubmitError(
        error instanceof ListingRequestError
          ? error.message
          : "Your listing could not be created. Please try again.",
      );
      if (error instanceof ListingRequestError) {
        setErrors(error.fields);
        requestAnimationFrame(() =>
          formRef.current
            ?.querySelector<HTMLElement>('[aria-invalid="true"]')
            ?.focus(),
        );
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

  return (
    <>
      {created && (
        <ListingCreatedPreview
          listing={created}
          onReset={reset}
          focusRef={successRef}
        />
      )}
      <form ref={formRef} hidden={!!created} noValidate onSubmit={submit}>
        <fieldset
          disabled={submitting}
          className="space-y-7 rounded-2xl border border-border bg-card p-5 disabled:opacity-70 sm:p-8"
        >
          <legend className="sr-only">Listing details</legend>
          <ListingImages
            images={draft.images}
            onChange={(value) => updateDraft("images", value)}
            onBusyChange={setUploading}
            disabled={submitting}
            error={errors.images}
          />
          <ListingDetailsFields
            title={draft.title}
            description={draft.description}
            onTitleChange={(value) => updateDraft("title", value)}
            onDescriptionChange={(value) => updateDraft("description", value)}
            errors={errors}
          />
          <PriceQuantityFields
            price={draft.price}
            quantity={draft.quantity}
            onPriceChange={(value) => updateDraft("price", value)}
            onQuantityChange={(value) => updateDraft("quantity", value)}
            errors={errors}
          />
          <RegionPicker
            key={created?.id ?? "draft"}
            value={draft.region}
            onChange={(value) => updateDraft("region", value)}
            error={errors.region}
          />
          <LogisticsFields
            methods={draft.methods}
            distances={draft.distances}
            onMethodsChange={(value) => updateDraft("methods", value)}
            onDistancesChange={(value) => updateDraft("distances", value)}
            errors={errors}
          />
          <div className="border-t border-border pt-6">
            {(Object.keys(errors).length > 0 || submitError) && (
              <p role="alert" className="mb-4 text-sm text-destructive">
                {submitError || "Please check the highlighted fields."}
              </p>
            )}
            <div className="flex flex-col-reverse gap-4 sm:flex-row sm:items-center sm:justify-between">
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
                {submitting ? "Creating…" : "Create"}
              </button>
              <label className="inline-flex min-h-11 cursor-pointer items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  name="hidden"
                  checked={draft.hidden}
                  onChange={(event) =>
                    updateDraft("hidden", event.target.checked)
                  }
                  className="size-5 rounded border-input accent-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                />{" "}
                Create with Hidden status
              </label>
            </div>
          </div>
        </fieldset>
      </form>
    </>
  );
}
