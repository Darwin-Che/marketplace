"use client";

import type { EditableListing } from "@/lib/api";
import { useListingForm } from "@/lib/use-listing-form";
import { ListingFormActions } from "@/components/publish/listing-form-actions";
import { ListingDetailsFields } from "@/components/publish/listing-details-fields";
import { PriceQuantityFields } from "@/components/publish/price-quantity-fields";
import { ListingCreatedPreview } from "@/components/publish/listing-created-preview";
import { ListingImages } from "@/components/publish/listing-images";
import { LogisticsFields } from "@/components/publish/logistics-fields";
import { RegionPicker } from "@/components/publish/region-picker";

export function ListingForm({
  initialListing,
}: {
  initialListing?: EditableListing;
}) {
  const {
    editing,
    draft,
    errors,
    submitting,
    uploading,
    saved,
    created,
    errorMessage,
    canReturnToListings,
    formRef,
    successRef,
    updateDraft,
    submit,
    reset,
    setUploading,
  } = useListingForm(initialListing);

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
          <ListingFormActions
            editing={editing}
            status={draft.status}
            onStatusChange={(value) => updateDraft("status", value)}
            submitting={submitting}
            uploading={uploading}
            saved={saved}
            errorMessage={errorMessage}
            canReturnToListings={canReturnToListings}
          />
        </fieldset>
      </form>
    </>
  );
}
