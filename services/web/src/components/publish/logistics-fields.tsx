"use client";

import type { Dispatch, SetStateAction } from "react";
import type { ListingDraft, DraftErrors } from "@/lib/publish-listing";
import { FieldError, fieldClass } from "@/components/publish/form-fields";

type Props = {
  methods: ListingDraft["methods"];
  distances: ListingDraft["distances"];
  onMethodsChange: Dispatch<SetStateAction<ListingDraft["methods"]>>;
  onDistancesChange: Dispatch<SetStateAction<ListingDraft["distances"]>>;
  errors: Pick<DraftErrors, "methods" | "dropoffDistance" | "deliveryDistance">;
};

export function LogisticsFields({
  methods,
  distances,
  onMethodsChange,
  onDistancesChange,
  errors,
}: Props) {
  return (
    <fieldset>
      <legend className="text-sm font-semibold">
        Logistics{" "}
        <span className="font-normal text-muted-foreground">(required)</span>
      </legend>
      <p id="logistics-help" className="mt-2 text-xs text-muted-foreground">
        Select all methods you offer. Set a maximum distance for each dropoff or
        delivery option.
      </p>
      <FieldError field="methods" errors={errors} />
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        {(["pickup", "dropoff", "delivery"] as const).map((method) => {
          const selected = methods.includes(method);
          const distanceField =
            method === "pickup" ? null : (`${method}Distance` as const);
          return (
            <div
              key={method}
              className={`rounded-lg border p-3 ${selected ? "border-primary bg-accent/40" : "border-border"}`}
            >
              <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm font-medium capitalize">
                <input
                  type="checkbox"
                  name="methods"
                  value={method}
                  checked={selected}
                  onChange={(event) => {
                    const checked = event.target.checked;
                    onMethodsChange((current) =>
                      checked
                        ? [...current, method]
                        : current.filter((item) => item !== method),
                    );
                  }}
                  aria-invalid={!!errors.methods}
                  aria-describedby={`logistics-help${errors.methods ? " methods-error" : ""}`}
                  className="size-5 rounded border-input accent-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                />
                {method}
              </label>
              {selected && method !== "pickup" && distanceField && (
                <div className="mt-2">
                  <label
                    htmlFor={`listing-${method}-distance`}
                    className="text-xs font-medium"
                  >
                    <span className="sr-only">{method} </span>Maximum distance
                    (km, required)
                  </label>
                  <input
                    id={`listing-${method}-distance`}
                    name={distanceField}
                    type="number"
                    inputMode="decimal"
                    min="0"
                    step="any"
                    required
                    value={distances[method]}
                    onChange={(event) =>
                      onDistancesChange((current) => ({
                        ...current,
                        [method]: event.target.value,
                      }))
                    }
                    placeholder="100"
                    aria-invalid={!!errors[distanceField]}
                    aria-describedby={
                      errors[distanceField]
                        ? `${distanceField}-error`
                        : undefined
                    }
                    className={fieldClass}
                  />
                  <FieldError field={distanceField} errors={errors} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </fieldset>
  );
}
