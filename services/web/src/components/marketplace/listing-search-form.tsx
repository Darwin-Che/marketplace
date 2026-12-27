"use client";

import { ArrowUpLeft, Search } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { readSuggestions, SEARCH_QUERY_LIMIT } from "@/lib/listings/shared";

export function ListingSearchForm({
  header = false,
  initialQuery = "",
}: {
  header?: boolean;
  initialQuery?: string;
}) {
  const listId = useId();
  const input = useRef<HTMLInputElement>(null);
  const composing = useRef(false);
  const [query, setQuery] = useState("");
  const [titles, setTitles] = useState<string[]>([]);
  const [active, setActive] = useState(-1);
  const open = titles.length > 0;
  const activeId = titles[active] ? `${listId}-${active}` : undefined;

  function suggest(value: string) {
    const next = value.trim();
    if (next === query) return;
    setQuery(next);
    setTitles([]);
    setActive(-1);
  }

  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: query });
        const response = await fetch(`/search/suggestions?${params}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        const matches = await readSuggestions(response);
        if (!controller.signal.aborted) setTitles(matches);
      } catch {
        // Suggestions are optional. The ordinary GET form always stays usable.
      }
    }, 180);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  useEffect(() => {
    if (activeId)
      document.getElementById(activeId)?.scrollIntoView({ block: "nearest" });
  }, [activeId]);

  function choose(title: string) {
    const field = input.current;
    if (!field) return;
    field.value = title;
    suggest("");
    field.form?.requestSubmit();
  }

  return (
    <form
      action="/search"
      role="search"
      aria-label={header ? "Marketplace search" : "Find listings"}
      className={
        header
          ? "relative mx-1 flex h-11 min-w-[140px] flex-1 items-center rounded-lg border border-transparent bg-muted pl-3 focus-within:border-ring"
          : "relative mb-8 flex max-w-2xl flex-wrap gap-3"
      }
    >
      <input
        ref={input}
        id={header ? undefined : "listing-query"}
        type="search"
        name="q"
        role="combobox"
        aria-label="Search listings"
        aria-expanded={open}
        aria-autocomplete="list"
        aria-controls={open ? listId : undefined}
        aria-activedescendant={activeId}
        autoComplete="off"
        maxLength={SEARCH_QUERY_LIMIT}
        defaultValue={initialQuery}
        placeholder={header ? "Search listings" : "What are you looking for?"}
        className={
          header
            ? "h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            : "h-12 min-w-0 flex-1 rounded-lg border border-input bg-background px-4 outline-none focus:border-ring focus:ring-2 focus:ring-ring/20"
        }
        onFocus={(event) => suggest(event.currentTarget.value)}
        onChange={(event) => {
          if (!composing.current) suggest(event.currentTarget.value);
        }}
        onBlur={() => {
          composing.current = false;
          suggest("");
        }}
        onCompositionStart={() => {
          composing.current = true;
          suggest("");
        }}
        onCompositionEnd={(event) => {
          composing.current = false;
          if (event.currentTarget === document.activeElement)
            suggest(event.currentTarget.value);
        }}
        onKeyDown={(event) => {
          if (event.nativeEvent.isComposing || composing.current) return;
          if (event.key === "Escape" && query) {
            event.preventDefault();
            suggest("");
          } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            if (!open) {
              suggest(event.currentTarget.value);
              return;
            }
            event.preventDefault();
            const down = event.key === "ArrowDown";
            setActive(
              down
                ? (active + 1) % titles.length
                : active <= 0
                  ? titles.length - 1
                  : active - 1,
            );
          } else if (event.key === "Enter" && titles[active]) {
            event.preventDefault();
            choose(titles[active]);
          }
        }}
      />
      <button
        type="submit"
        aria-label={header ? "Submit search" : undefined}
        className={
          header
            ? "grid size-11 shrink-0 place-items-center rounded-lg text-muted-foreground hover:bg-border hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
            : "inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        }
      >
        <Search size={header ? 19 : 18} aria-hidden="true" />
        {!header && "Search"}
      </button>
      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Suggested searches"
          className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-[min(18rem,42dvh)] overflow-y-auto overscroll-contain rounded-xl border border-border bg-popover p-1 shadow-lg"
        >
          {titles.map((title, index) => {
            const match = title.toLowerCase().indexOf(query.toLowerCase());
            return (
              <li key={title} role="presentation">
                <button
                  type="button"
                  role="option"
                  tabIndex={-1}
                  id={`${listId}-${index}`}
                  aria-selected={index === active}
                  aria-label={title}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(title)}
                  className="flex min-h-11 w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm hover:bg-muted aria-selected:bg-accent aria-selected:text-accent-foreground"
                >
                  <Search
                    size={16}
                    className="shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <span className="min-w-0 flex-1 break-words">
                    {match < 0 ? (
                      title
                    ) : (
                      <>
                        {title.slice(0, match)}
                        <strong className="text-primary">
                          {title.slice(match, match + query.length)}
                        </strong>
                        {title.slice(match + query.length)}
                      </>
                    )}
                  </span>
                  <ArrowUpLeft
                    size={16}
                    className="shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <span className="sr-only" role="status">
        {open
          ? `${titles.length} search suggestions available. Use the arrow keys to select.`
          : ""}
      </span>
    </form>
  );
}
