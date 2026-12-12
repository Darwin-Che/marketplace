import type { DraftErrors } from "@/lib/publish-listing";

export const fieldClass =
  "mt-2 h-11 w-full rounded-lg border border-input bg-background px-3 text-base outline-none focus:border-ring focus:ring-2 focus:ring-ring/20 aria-invalid:border-destructive sm:text-sm";

export function FieldError({
  field,
  errors,
}: {
  field: keyof DraftErrors;
  errors: DraftErrors;
}) {
  const message = errors[field];
  return message ? (
    <p id={`${field}-error`} className="mt-2 text-sm text-destructive">
      {message}
    </p>
  ) : null;
}
