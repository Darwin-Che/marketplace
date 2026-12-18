"use client";

import { Check, MapPin } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import type { region } from "@/lib/api";
import { findCityRegion, searchRegions } from "@/lib/regions";

type SearchResult = { key: string } & (
  { status: "loading" | "error" } | { status: "success"; items: region[] }
);

export function RegionPicker({
  value,
  onChange,
  error,
}: {
  value: region | null;
  onChange: (value: region | null) => void;
  error?: string;
}) {
  const [city, setCity] = useState<region | null>(
    value?.postal_code === null ? value : null,
  );
  const [cityQuery, setCityQuery] = useState(
    value ? `${value.city}, ${value.state_code}` : "",
  );
  const [postalQuery, setPostalQuery] = useState(value?.postal_code ?? "");
  const [confirming, setConfirming] = useState(false);
  const [selectionError, setSelectionError] = useState("");
  const confirmation = useRef<AbortController | null>(null);

  useEffect(() => () => confirmation.current?.abort(), []);

  function cancelConfirmation() {
    confirmation.current?.abort();
    confirmation.current = null;
    setConfirming(false);
    setSelectionError("");
  }

  function chooseCity(option: region) {
    cancelConfirmation();
    setCity(option);
    setCityQuery(option.label);
    setPostalQuery("");
    onChange(option);
  }

  async function choosePostal(option: region) {
    cancelConfirmation();
    const controller = new AbortController();
    confirmation.current = controller;
    setConfirming(true);
    try {
      const generic =
        city?.city === option.city && city.state_code === option.state_code
          ? city
          : await findCityRegion(option, controller.signal);
      if (controller.signal.aborted) return;
      setCity(generic);
      setCityQuery(generic.label);
      setPostalQuery(option.postal_code ?? "");
      onChange(option);
    } catch {
      if (!controller.signal.aborted) {
        setSelectionError(
          "Could not confirm that region. Please select the postal code again.",
        );
      }
    } finally {
      if (!controller.signal.aborted) {
        confirmation.current = null;
        setConfirming(false);
      }
    }
  }

  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-semibold">
        Region{" "}
        <span className="font-normal text-muted-foreground">(required)</span>
      </legend>
      <div className="grid gap-4 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <RegionSearchField
          kind="city"
          query={cityQuery}
          selected={city}
          error={error}
          onQueryChange={(query) => {
            cancelConfirmation();
            setCityQuery(query);
            setCity(null);
            setPostalQuery("");
            onChange(null);
          }}
          onSelect={chooseCity}
        />
        <RegionSearchField
          kind="postal"
          query={postalQuery}
          scope={city}
          selected={value?.postal_code ? value : null}
          error={error && postalQuery ? error : undefined}
          onQueryChange={(query) => {
            cancelConfirmation();
            setPostalQuery(query);
            onChange(query.trim() ? null : city);
          }}
          onSelect={choosePostal}
        />
      </div>
      <p className="text-xs text-muted-foreground">
        Choose a city and optionally add a postal code, or start with a postal
        code to fill in the city.
        {city &&
          ` Postal suggestions are limited to ${city.label}. Clear the city to search anywhere.`}
      </p>
      {confirming && (
        <p role="status" className="text-sm text-muted-foreground">
          Confirming region…
        </p>
      )}
      {selectionError && (
        <p role="alert" className="text-sm text-destructive">
          {selectionError}
        </p>
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
    </fieldset>
  );
}

function RegionSearchField({
  kind,
  query,
  selected,
  scope,
  error,
  onQueryChange,
  onSelect,
}: {
  kind: "city" | "postal";
  query: string;
  selected: region | null;
  scope?: region | null;
  error?: string;
  onQueryChange: (query: string) => void;
  onSelect: (option: region) => void;
}) {
  const id = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [search, setSearch] = useState<SearchResult | null>(null);
  const searchQuery = query.trim();
  const scopeCity = scope?.city;
  const scopeState = scope?.state_code;
  const key = JSON.stringify([searchQuery, scopeCity, scopeState]);
  const validQuery =
    !!searchQuery &&
    (kind === "postal"
      ? /^[0-9]+$/.test(searchQuery)
      : !/^[0-9]+$/.test(searchQuery));
  const currentSearch = search?.key === key ? search : null;
  const results = selected
    ? [selected]
    : currentSearch?.status === "success"
      ? currentSearch.items
      : [];
  const loading =
    !selected &&
    validQuery &&
    (!currentSearch || currentSearch.status === "loading");
  const message = selected
    ? ""
    : !searchQuery
      ? kind === "postal"
        ? "Enter a postal code to search."
        : "Type a city or state to search."
      : !validQuery
        ? kind === "postal"
          ? "Enter digits only for a postal code."
          : "Enter a city or state name."
        : loading
          ? "Searching regions…"
          : currentSearch?.status === "error"
            ? "Could not load suggestions. Edit your search or focus the field again to retry."
            : !results.length
              ? kind === "postal" && scope
                ? `No matching postal codes in ${scope.label}.`
                : "No matching regions. Try another search."
              : "";
  const listId = `${id}-suggestions`;

  useEffect(() => {
    if (!open || !validQuery || selected) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setSearch({ key, status: "loading" });
      try {
        const items = await searchRegions(
          searchQuery,
          controller.signal,
          undefined,
          scopeCity && scopeState
            ? { city: scopeCity, state_code: scopeState }
            : undefined,
        );
        if (!controller.signal.aborted)
          setSearch({ key, status: "success", items });
      } catch {
        if (!controller.signal.aborted) setSearch({ key, status: "error" });
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, validQuery, selected, key, searchQuery, scopeCity, scopeState]);

  useEffect(() => {
    if (open)
      document
        .getElementById(`${id}-option-${active}`)
        ?.scrollIntoView({ block: "nearest" });
  }, [id, open, active]);

  function select(option: region) {
    onSelect(option);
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
      <label htmlFor={id} className="text-sm font-medium">
        {kind === "city" ? "City / State" : "Postal code"}
        {kind === "postal" && (
          <span className="font-normal text-muted-foreground"> (optional)</span>
        )}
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
          name={kind === "city" ? "region" : "postal_code"}
          type="text"
          inputMode={kind === "postal" ? "numeric" : undefined}
          maxLength={kind === "postal" ? 5 : undefined}
          role="combobox"
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={listId}
          aria-activedescendant={
            open && results[active] ? `${id}-option-${active}` : undefined
          }
          aria-invalid={!!error}
          aria-describedby={`${id}-help`}
          value={query}
          placeholder={kind === "city" ? "Search city or state" : "e.g. 02108"}
          onFocus={() => {
            setOpen(true);
            setActive(0);
          }}
          onChange={(event) => {
            onQueryChange(event.target.value);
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
            } else if (event.key === "Enter" && open) {
              event.preventDefault();
              if (results[active]) select(results[active]);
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
            aria-label={
              kind === "city"
                ? "City and state suggestions"
                : "Postal code suggestions"
            }
            aria-busy={loading}
            className="absolute inset-x-0 top-full z-20 mt-1 max-h-60 overflow-y-auto rounded-lg border border-border bg-popover p-1 shadow-lg"
          >
            {results.map((option, index) => (
              <li key={option.id} role="presentation">
                <button
                  id={`${id}-option-${index}`}
                  type="button"
                  role="option"
                  tabIndex={-1}
                  aria-selected={option.id === selected?.id}
                  onMouseDown={(event) => event.preventDefault()}
                  onPointerMove={() => setActive(index)}
                  onClick={() => select(option)}
                  className={`flex min-h-11 w-full items-center justify-between gap-3 rounded-md px-3 py-2 text-left text-sm ${index === active ? "bg-accent text-accent-foreground" : "hover:bg-muted"}`}
                >
                  <span>{option.label}</span>
                  {option.id === selected?.id && (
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
                {message}
              </li>
            )}
          </ul>
        )}
      </div>
      <span id={`${id}-help`} className="sr-only">
        {kind === "city"
          ? "Select a city and state, or enter a postal code in the next field."
          : "Select a postal suggestion, or leave blank to use the selected city."}
        {error && ` ${error}`}
      </span>
      <span role="status" className="sr-only">
        {open
          ? message || `${results.length} suggestions available.`
          : selected
            ? `${selected.label} selected.`
            : ""}
      </span>
    </div>
  );
}
