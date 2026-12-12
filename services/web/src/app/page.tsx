import { ListingGrid } from "@/components/marketplace/listing-grid";
import { demoListings } from "@/lib/demo-listings";

export default function Home() {
  return (
    <section aria-labelledby="discover-title">
      <div className="mb-7">
        {/*<h1
          id="discover-title"
          className="text-2xl font-bold tracking-tight sm:text-3xl"
        >
          Discover
        </h1>
        <p className="mt-2 text-sm text-muted-foreground sm:text-base">
          Find something useful. Give it a new home.
        </p>*/}
      </div>
      <ListingGrid listings={demoListings} />
    </section>
  );
}
