import { PublishForm } from "@/components/publish/publish-form";

export default function PublishPage() {
  return (
    <section aria-labelledby="publish-title" className="mx-auto max-w-3xl">
      <h1
        id="publish-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Publish a listing
      </h1>
      <p className="mt-2 text-sm text-muted-foreground sm:text-base">
        Give something a new home. Share what you’re selling with the community.
      </p>
      <p className="mb-7 mt-4 rounded-lg bg-accent px-4 py-3 text-sm text-accent-foreground">
        Preview mode: create a local listing preview. Nothing is uploaded or
        saved.
      </p>
      <PublishForm />
    </section>
  );
}
