"use client";

import { useState } from "react";

const FOLD_AFTER_CHARACTERS = 320;

/** Long descriptions start folded, with a "Show more" button. */
export function ListingDescription({ text }: { text: string | null }) {
  const [expanded, setExpanded] = useState(false);

  if (!text) {
    return (
      <p className="mt-3 leading-relaxed text-muted-foreground">
        No description provided.
      </p>
    );
  }

  const foldable = text.length > FOLD_AFTER_CHARACTERS;
  return (
    <>
      <p
        id="listing-description"
        className={`mt-3 whitespace-pre-wrap leading-relaxed text-muted-foreground [overflow-wrap:anywhere] ${foldable && !expanded ? "line-clamp-5" : ""}`}
      >
        {text}
      </p>
      {foldable && (
        <button
          type="button"
          onClick={() => setExpanded((value) => !value)}
          aria-expanded={expanded}
          aria-controls="listing-description"
          className="mt-2 rounded text-sm font-medium text-primary underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {expanded ? "Show less" : "Show more"}
        </button>
      )}
    </>
  );
}
