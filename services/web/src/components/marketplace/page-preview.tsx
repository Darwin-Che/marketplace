import Link from "next/link";

export function PagePreview({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <section aria-labelledby="page-title" className="max-w-2xl">
      <h1
        id="page-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        {title}
      </h1>
      <p className="mt-2 text-muted-foreground">{description}</p>
      <div className="mt-8 rounded-xl border border-border bg-card p-6 sm:p-8">
        <p className="font-semibold">Coming soon</p>
        <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
          This part of Marketplace is on its way. You can keep exploring
          listings in the meantime.
        </p>
        <Link
          href="/"
          className="mt-5 inline-flex min-h-11 items-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Explore listings
        </Link>
      </div>
    </section>
  );
}
