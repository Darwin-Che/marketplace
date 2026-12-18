import { FieldError, fieldClass } from "@/components/publish/form-fields";
import {
  DESCRIPTION_LIMIT,
  TITLE_LIMIT,
  limitUnicode,
  unicodeLength,
  type DraftErrors,
} from "@/lib/publish-listing";

type Props = {
  title: string;
  description: string;
  onTitleChange: (value: string) => void;
  onDescriptionChange: (value: string) => void;
  errors: Pick<DraftErrors, "title" | "description">;
};

export function ListingDetailsFields({
  title,
  description,
  onTitleChange,
  onDescriptionChange,
  errors,
}: Props) {
  return (
    <>
      <div>
        <div className="flex items-baseline justify-between gap-3">
          <label htmlFor="listing-title" className="text-sm font-semibold">
            Title{" "}
            <span className="font-normal text-muted-foreground">
              (required)
            </span>
          </label>
          <span id="title-count" className="text-xs text-muted-foreground">
            {unicodeLength(title)} / {TITLE_LIMIT}
          </span>
        </div>
        <input
          id="listing-title"
          name="title"
          type="text"
          required
          value={title}
          onChange={(event) =>
            onTitleChange(
              (event.nativeEvent as InputEvent).isComposing
                ? event.target.value
                : limitUnicode(event.target.value, TITLE_LIMIT),
            )
          }
          onCompositionEnd={(event) =>
            onTitleChange(limitUnicode(event.currentTarget.value, TITLE_LIMIT))
          }
          onBlur={() => onTitleChange(title.trim())}
          placeholder="What are you selling?"
          aria-invalid={!!errors.title}
          aria-describedby={`title-count${errors.title ? " title-error" : ""}`}
          className={fieldClass}
        />
        <FieldError field="title" errors={errors} />
      </div>
      <div>
        <div className="flex items-baseline justify-between gap-3">
          <label
            htmlFor="listing-description"
            className="text-sm font-semibold"
          >
            Description{" "}
            <span className="font-normal text-muted-foreground">
              (required)
            </span>
          </label>
          <span
            id="description-count"
            className="text-xs text-muted-foreground"
          >
            {unicodeLength(description)} / {DESCRIPTION_LIMIT}
          </span>
        </div>
        <textarea
          id="listing-description"
          name="description"
          required
          rows={6}
          value={description}
          onChange={(event) =>
            onDescriptionChange(
              (event.nativeEvent as InputEvent).isComposing
                ? event.target.value
                : limitUnicode(event.target.value, DESCRIPTION_LIMIT),
            )
          }
          onCompositionEnd={(event) =>
            onDescriptionChange(
              limitUnicode(event.currentTarget.value, DESCRIPTION_LIMIT),
            )
          }
          placeholder="Describe its condition, features, and anything a buyer should know."
          aria-invalid={!!errors.description}
          aria-describedby={`description-count${errors.description ? " description-error" : ""}`}
          className={`${fieldClass} h-auto min-h-36 resize-y py-3`}
        />
        <FieldError field="description" errors={errors} />
      </div>
    </>
  );
}
