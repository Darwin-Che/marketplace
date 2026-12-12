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
      <PublishForm />
    </section>
  );
}
