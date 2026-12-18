import { FieldError, fieldClass } from "@/components/publish/form-fields";
import type { DraftErrors } from "@/lib/publish-listing";

type Props = {
  price: string;
  quantity: string;
  onPriceChange: (value: string) => void;
  onQuantityChange: (value: string) => void;
  errors: Pick<DraftErrors, "price" | "quantity">;
};

export function PriceQuantityFields({
  price,
  quantity,
  onPriceChange,
  onQuantityChange,
  errors,
}: Props) {
  return (
    <div className="grid gap-6 sm:grid-cols-2">
      <div>
        <label htmlFor="listing-price" className="text-sm font-semibold">
          Price (USD){" "}
          <span className="font-normal text-muted-foreground">(optional)</span>
        </label>
        <input
          id="listing-price"
          name="price"
          type="number"
          inputMode="decimal"
          min="0"
          step="0.01"
          value={price}
          onChange={(event) => onPriceChange(event.target.value)}
          placeholder="0.00"
          aria-invalid={!!errors.price}
          aria-describedby={`price-help${errors.price ? " price-error" : ""}`}
          className={fieldClass}
        />
        <p id="price-help" className="mt-2 text-xs text-muted-foreground">
          Leave blank to offer it for free.
        </p>
        <FieldError field="price" errors={errors} />
      </div>
      <div>
        <label htmlFor="listing-quantity" className="text-sm font-semibold">
          Number of copies{" "}
          <span className="font-normal text-muted-foreground">(optional)</span>
        </label>
        <input
          id="listing-quantity"
          name="quantity"
          type="number"
          inputMode="numeric"
          min="1"
          step="1"
          value={quantity}
          onChange={(event) => onQuantityChange(event.target.value)}
          placeholder="1"
          aria-invalid={!!errors.quantity}
          aria-describedby={`quantity-help${errors.quantity ? " quantity-error" : ""}`}
          className={fieldClass}
        />
        <p id="quantity-help" className="mt-2 text-xs text-muted-foreground">
          Leave blank for one copy.
        </p>
        <FieldError field="quantity" errors={errors} />
      </div>
    </div>
  );
}
