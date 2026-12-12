"use client";

import Image from "next/image";
import { CheckCircle2, LoaderCircle, Plus } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import type { Listing, Logistics, region } from "@/lib/api";
import { ListingImages } from "@/components/publish/listing-images";
import { RegionPicker } from "@/components/publish/region-picker";
import {
  createMockListing, DESCRIPTION_LIMIT, limitUnicode, prepareListing, TITLE_LIMIT, unicodeLength,
  type DraftErrors, type ListingImage,
} from "@/lib/publish-listing";

const fieldClass = "mt-2 h-11 w-full rounded-lg border border-input bg-background px-3 text-base outline-none focus:border-ring focus:ring-2 focus:ring-ring/20 aria-invalid:border-destructive sm:text-sm";

function FieldError({ field, errors }: { field: string; errors: DraftErrors }) {
  const message = errors[field as keyof DraftErrors];
  return message ? <p id={`${field}-error`} className="mt-2 text-sm text-destructive">{message}</p> : null;
}

export function PublishForm() {
  const [images, setImages] = useState<ListingImage[]>([]);
  const [addingImages, setAddingImages] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [quantity, setQuantity] = useState("");
  const [selectedRegion, setSelectedRegion] = useState<region | null>(null);
  const [method, setMethod] = useState<Logistics["method"] | "">("");
  const [distance, setDistance] = useState("");
  const [hidden, setHidden] = useState(false);
  const [errors, setErrors] = useState<DraftErrors>({});
  const [submitError, setSubmitError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [created, setCreated] = useState<Listing | null>(null);
  const submittingRef = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);
  const successRef = useRef<HTMLDivElement>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submittingRef.current || addingImages) return;
    setSubmitError("");
    const result = prepareListing({ images, title, description, price, quantity, region: selectedRegion, method, distance, hidden });
    const validationErrors: DraftErrors = { ...result.errors };
    for (const field of ["price", "quantity", "distance"] as const) {
      const input = event.currentTarget.elements.namedItem(field) as HTMLInputElement | null;
      if (input?.validity.badInput) validationErrors[field] = "Enter a valid number.";
    }
    setTitle(title.trim());
    if (Object.keys(validationErrors).length || !result.data) {
      setErrors(validationErrors);
      requestAnimationFrame(() => formRef.current?.querySelector<HTMLElement>(validationErrors.images ? "[data-add-images]" : '[aria-invalid="true"]')?.focus());
      return;
    }
    setErrors({});
    submittingRef.current = true;
    setSubmitting(true);
    try {
      const response = await createMockListing(result.data);
      setCreated(response);
      requestAnimationFrame(() => {
        successRef.current?.focus();
        successRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    } catch {
      setSubmitError("Your listing could not be created. Please try again.");
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  function reset() {
    setCreated(null);
    setImages([]);
    setTitle("");
    setDescription("");
    setPrice("");
    setQuantity("");
    setSelectedRegion(null);
    setMethod("");
    setDistance("");
    setHidden(false);
    setErrors({});
    setSubmitError("");
    requestAnimationFrame(() => document.getElementById("listing-title")?.focus());
  }

  return (
    <>
      {created && (
        <div ref={successRef} tabIndex={-1} className="rounded-2xl border border-primary/25 bg-card p-5 outline-none sm:p-8">
          <div role="status" className="flex items-center gap-2 font-semibold text-primary"><CheckCircle2 size={22} aria-hidden="true" /> Listing created</div>
          <p className="mt-2 text-sm text-muted-foreground">This is a local preview. Your listing hasn’t been published or saved.</p>
          <div className="relative mt-6 aspect-video overflow-hidden rounded-xl bg-secondary"><Image src={created.cover_image} alt={created.title} fill sizes="(min-width: 768px) 700px, 90vw" unoptimized className="object-contain" /></div>
          <div className="mt-5 flex flex-wrap items-start justify-between gap-3">
            <h2 className="break-words text-xl font-bold">{created.title}</h2>
            <span className="rounded-full bg-accent px-3 py-1 text-xs font-semibold text-primary">{created.status === "hidden" ? "Hidden" : "Available"}</span>
          </div>
          <p className="mt-3 text-lg font-semibold text-primary">{created.price === 0 ? "Free" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(created.price)}</p>
          <p className="mt-2 text-sm text-muted-foreground">{created.quantity} {created.quantity === 1 ? "copy" : "copies"} · {created.images.length} {created.images.length === 1 ? "image" : "images"}</p>
          <p className="mt-4 whitespace-pre-wrap break-words text-sm leading-relaxed">{created.description}</p>
          <dl className="mt-5 space-y-2 border-t border-border pt-4 text-sm">
            <div><dt className="inline font-semibold">Region: </dt><dd className="inline">{created.region.label}</dd></div>
            <div><dt className="inline font-semibold">Logistics: </dt><dd className="inline capitalize">{created.logistics[0].method}{created.logistics[0].max_distance_km !== null ? ` · ${created.logistics[0].max_distance_km} km` : ""}</dd></div>
          </dl>
          <button type="button" onClick={reset} className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"><Plus size={18} aria-hidden="true" /> Create another listing</button>
        </div>
      )}
      <form ref={formRef} hidden={!!created} noValidate onSubmit={submit}>
        <fieldset disabled={submitting} className="space-y-7 rounded-2xl border border-border bg-card p-5 disabled:opacity-70 sm:p-8">
          <legend className="sr-only">Listing details</legend>
          <ListingImages images={images} onChange={setImages} onBusyChange={setAddingImages} disabled={submitting} error={images.length ? undefined : errors.images} />
          <div>
            <div className="flex items-baseline justify-between gap-3">
              <label htmlFor="listing-title" className="text-sm font-semibold">Title <span className="font-normal text-muted-foreground">(required)</span></label>
              <span id="title-count" className="text-xs text-muted-foreground">{unicodeLength(title)} / {TITLE_LIMIT}</span>
            </div>
            <input id="listing-title" name="title" type="text" required value={title} onChange={(event) => setTitle((event.nativeEvent as InputEvent).isComposing ? event.target.value : limitUnicode(event.target.value, TITLE_LIMIT))} onCompositionEnd={(event) => setTitle(limitUnicode(event.currentTarget.value, TITLE_LIMIT))} onBlur={() => setTitle((value) => value.trim())} placeholder="What are you selling?" aria-invalid={!!errors.title} aria-describedby={`title-count${errors.title ? " title-error" : ""}`} className={fieldClass} />
            <FieldError field="title" errors={errors} />
          </div>
          <div>
            <div className="flex items-baseline justify-between gap-3">
              <label htmlFor="listing-description" className="text-sm font-semibold">Description <span className="font-normal text-muted-foreground">(required)</span></label>
              <span id="description-count" className="text-xs text-muted-foreground">{unicodeLength(description)} / {DESCRIPTION_LIMIT}</span>
            </div>
            <textarea id="listing-description" name="description" required rows={6} value={description} onChange={(event) => setDescription((event.nativeEvent as InputEvent).isComposing ? event.target.value : limitUnicode(event.target.value, DESCRIPTION_LIMIT))} onCompositionEnd={(event) => setDescription(limitUnicode(event.currentTarget.value, DESCRIPTION_LIMIT))} placeholder="Describe its condition, features, and anything a buyer should know." aria-invalid={!!errors.description} aria-describedby={`description-count${errors.description ? " description-error" : ""}`} className={`${fieldClass} h-auto min-h-36 resize-y py-3`} />
            <FieldError field="description" errors={errors} />
          </div>
          <div className="grid gap-6 sm:grid-cols-2">
            <div>
              <label htmlFor="listing-price" className="text-sm font-semibold">Price (USD) <span className="font-normal text-muted-foreground">(optional)</span></label>
              <input id="listing-price" name="price" type="number" inputMode="decimal" min="0" step="0.01" value={price} onChange={(event) => setPrice(event.target.value)} placeholder="0.00" aria-invalid={!!errors.price} aria-describedby={`price-help${errors.price ? " price-error" : ""}`} className={fieldClass} />
              <p id="price-help" className="mt-2 text-xs text-muted-foreground">Leave blank to offer it for free.</p><FieldError field="price" errors={errors} />
            </div>
            <div>
              <label htmlFor="listing-quantity" className="text-sm font-semibold">Number of copies <span className="font-normal text-muted-foreground">(optional)</span></label>
              <input id="listing-quantity" name="quantity" type="number" inputMode="numeric" min="1" step="1" value={quantity} onChange={(event) => setQuantity(event.target.value)} placeholder="1" aria-invalid={!!errors.quantity} aria-describedby={`quantity-help${errors.quantity ? " quantity-error" : ""}`} className={fieldClass} />
              <p id="quantity-help" className="mt-2 text-xs text-muted-foreground">Leave blank for one copy.</p><FieldError field="quantity" errors={errors} />
            </div>
          </div>
          <RegionPicker key={created?.id ?? "draft"} value={selectedRegion} onChange={setSelectedRegion} error={errors.region} />
          <div className="grid gap-6 sm:grid-cols-2">
            <div>
              <label htmlFor="listing-logistics" className="text-sm font-semibold">Logistics <span className="font-normal text-muted-foreground">(required)</span></label>
              <select id="listing-logistics" name="method" required value={method} onChange={(event) => setMethod(event.target.value as Logistics["method"])} aria-invalid={!!errors.method} aria-describedby={errors.method ? "method-error" : undefined} className={fieldClass}>
                <option value="" disabled>Select a method</option><option value="pickup">Pickup</option><option value="dropoff">Dropoff</option><option value="delivery">Delivery</option>
              </select>
              <FieldError field="method" errors={errors} />
            </div>
            {(method === "dropoff" || method === "delivery") && (
              <div>
                <label htmlFor="listing-distance" className="text-sm font-semibold">Preferred distance <span className="font-normal text-muted-foreground">(required)</span></label>
                <div className="relative"><input id="listing-distance" name="distance" type="number" inputMode="decimal" min="0" step="any" required value={distance} onChange={(event) => setDistance(event.target.value)} placeholder="100" aria-invalid={!!errors.distance} aria-describedby={errors.distance ? "distance-error" : undefined} className={`${fieldClass} pr-12`} /><span className="pointer-events-none absolute bottom-3 right-3 text-sm text-muted-foreground">km</span></div>
                <FieldError field="distance" errors={errors} />
              </div>
            )}
          </div>
          <div className="border-t border-border pt-6">
            {(Object.keys(errors).length > 0 || submitError) && <p role="alert" className="mb-4 text-sm text-destructive">{submitError || "Please check the highlighted fields."}</p>}
            <div className="flex flex-col-reverse gap-4 sm:flex-row sm:items-center sm:justify-between">
              <button type="submit" disabled={submitting || addingImages} className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-7 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-50">{submitting && <LoaderCircle size={18} aria-hidden="true" className="animate-spin" />}{submitting ? "Creating…" : "Create"}</button>
              <label className="inline-flex min-h-11 cursor-pointer items-center gap-3 text-sm"><input type="checkbox" name="hidden" checked={hidden} onChange={(event) => setHidden(event.target.checked)} className="size-5 rounded border-input accent-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring" /> Create with Hidden status</label>
            </div>
          </div>
        </fieldset>
      </form>
    </>
  );
}
