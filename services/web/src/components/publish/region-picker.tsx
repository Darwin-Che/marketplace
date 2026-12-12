"use client";

import { Check, MapPin } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { region } from "@/lib/api";
import { mockRegions, rankRegions, type RegionOption } from "@/lib/regions";

export function RegionPicker({
  value,
  onChange,
  error,
}: {
  value: region | null;
  onChange: (value: region | null) => void;
  error?: string;
}) {
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(value?.label ?? "");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const results = rankRegions(mockRegions, value?.label === query ? "" : query);
  const listId = `${id}-suggestions`;

  useEffect(() => {
    if (open)
      document
        .getElementById(`${id}-option-${active}`)
        ?.scrollIntoView({ block: "nearest" });
  }, [id, open, active]);

  function select(option: RegionOption) {
    onChange(option);
    setQuery(option.label);
    inputRef.current?.focus();
    setOpen(false);
    setActive(0);
  }

  return (
    <div
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <label htmlFor={id} className="text-sm font-semibold">
        Region{" "}
        <span className="font-normal text-muted-foreground">(required)</span>
      </label>
      <div className="relative mt-2">
        <MapPin
          size={18}
          aria-hidden="true"
          className="pointer-events-none absolute left-3 top-3 text-muted-foreground"
        />
        <input
          ref={inputRef}
          id={id}
          name="region"
          type="text"
          role="combobox"
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          aria-activedescendant={
            open && results[active] ? `${id}-option-${active}` : undefined
          }
          aria-required="true"
          aria-invalid={!!error}
          aria-describedby={`${id}-help${error ? ` ${id}-error` : ""}`}
          value={query}
          placeholder="Search by postal code, city, or state"
          onFocus={() => {
            setOpen(true);
            setActive(0);
          }}
          onChange={(event) => {
            setQuery(event.target.value);
            onChange(null);
            setOpen(true);
            setActive(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              setOpen(true);
              setActive((current) =>
                !open
                  ? 0
                  : results.length
                    ? (current +
                        (event.key === "ArrowDown" ? 1 : -1) +
                        results.length) %
                      results.length
                    : 0,
              );
            } else if (event.key === "Enter" && open && results[active]) {
              event.preventDefault();
              select(results[active]);
            } else if (event.key === "Escape") {
              event.preventDefault();
              setOpen(false);
            }
          }}
          className="h-11 w-full rounded-lg border border-input bg-background pl-10 pr-4 text-base outline-none focus:border-ring focus:ring-2 focus:ring-ring/20 aria-invalid:border-destructive sm:text-sm"
        />
        {open && (
          <ul
            id={listId}
            role="listbox"
            aria-label="Region suggestions"
            className="absolute inset-x-0 top-full z-20 mt-1 max-h-60 overflow-y-auto rounded-lg border border-border bg-popover p-1 shadow-lg"
          >
            {results.map((option, index) => (
              <li key={option.id} role="presentation">
                <button
                  id={`${id}-option-${index}`}
                  type="button"
                  role="option"
                  tabIndex={-1}
                  aria-selected={option.id === value?.id}
                  onMouseDown={(event) => event.preventDefault()}
                  onPointerMove={() => setActive(index)}
                  onClick={() => select(option)}
                  className={`flex min-h-11 w-full items-center justify-between gap-3 rounded-md px-3 py-2 text-left text-sm ${index === active ? "bg-accent text-accent-foreground" : "hover:bg-muted"}`}
                >
                  <span>{option.label}</span>
                  {option.id === value?.id && (
                    <Check size={16} aria-hidden="true" className="shrink-0" />
                  )}
                </button>
              </li>
            ))}
            {!results.length && (
              <li
                role="presentation"
                className="px-3 py-4 text-sm text-muted-foreground"
              >
                No matching regions. Try another city or postal code.
              </li>
            )}
          </ul>
        )}
      </div>
      <p id={`${id}-help`} className="mt-2 text-xs text-muted-foreground">
        Select a suggestion to confirm your region. Sample US regions are
        available in this preview.
      </p>
      {error && (
        <p id={`${id}-error`} className="mt-2 text-sm text-destructive">
          {error}
        </p>
      )}
      <span role="status" className="sr-only">
        {open
          ? `${results.length} region suggestions available.`
          : value
            ? `${value.label} selected.`
            : ""}
      </span>
    </div>
  );
}
