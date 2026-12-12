"use client";

export default function Error({ retry }: { retry: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-border bg-card p-6">
      <h2 className="text-lg font-semibold">Unable to load this page</h2>
      <p className="mt-2 text-muted-foreground">
        Please try again in a moment.
      </p>
      <button
        type="button"
        onClick={retry}
        className="mt-4 min-h-11 rounded-lg bg-primary px-4 font-medium text-primary-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        Try again
      </button>
    </div>
  );
}
