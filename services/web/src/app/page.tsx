import {
  ListingCard,
  type Listing,
} from "@/components/marketplace/listing-card";
import { SiteHeader } from "@/components/marketplace/site-header";

// Presentation-only examples for the item-list demo.
const listings: Listing[] = [
  {
    id: "chair",
    title: "Reading chair",
    author: "Emma Wilson",
    postedAt: "2026-12-06",
    postedAtLabel: "Dec 6, 2026",
    price: "$85",
    coverImage:
      "https://images.unsplash.com/photo-1567538096630-e0c55bd6374c?auto=format&fit=crop&w=640&q=85",
    coverAlt: "Upholstered accent chair with wooden legs",
  },
  {
    id: "camera",
    title: "Film camera",
    author: "Daniel Kim",
    postedAt: "2026-12-06",
    postedAtLabel: "Dec 6, 2026",
    price: "$120",
    coverImage:
      "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=640&q=85",
    coverAlt: "Black camera with a lens on a neutral background",
  },
  {
    id: "bicycle",
    title: "City bicycle",
    author: "Alex Morgan",
    postedAt: "2026-12-05",
    postedAtLabel: "Dec 5, 2026",
    price: "$160",
    coverImage:
      "https://images.unsplash.com/photo-1485965120184-e220f721d03e?auto=format&fit=crop&w=640&q=85",
    coverAlt: "City bicycle leaning against a wall",
  },
  {
    id: "plant",
    title: "Monstera plant",
    author: "Sophie Chen",
    postedAt: "2026-12-05",
    postedAtLabel: "Dec 5, 2026",
    price: "$25",
    coverImage:
      "https://images.unsplash.com/photo-1501004318641-b39e6451bec6?auto=format&fit=crop&w=640&q=85",
    coverAlt: "Lush green houseplant leaves",
  },
  {
    id: "headphones",
    title: "Headphones",
    author: "James Park",
    postedAt: "2026-12-04",
    postedAtLabel: "Dec 4, 2026",
    price: "$45",
    coverImage:
      "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=640&q=85",
    coverAlt: "Over-ear headphones against a yellow background",
  },
  {
    id: "books",
    title: "Weekend reads",
    author: "Olivia Davis",
    postedAt: "2026-12-04",
    postedAtLabel: "Dec 4, 2026",
    price: "Free",
    coverImage:
      "https://images.unsplash.com/photo-1495446815901-a7297e633e8d?auto=format&fit=crop&w=640&q=85",
    coverAlt: "A collection of books on a shelf",
  },
];

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main
        id="main-content"
        className="mx-auto w-full max-w-[1200px] flex-1 px-4 pb-16 pt-10 sm:px-7 sm:pt-12 lg:px-10"
      >
        <section aria-label="Items for sale">
          <ul className="mx-auto grid max-w-[700px] grid-cols-1 gap-3 sm:gap-4 lg:max-w-none lg:grid-cols-2 lg:gap-5">
            {listings.map((listing) => (
              <li key={listing.id} className="min-w-0">
                <ListingCard listing={listing} />
              </li>
            ))}
          </ul>
        </section>
      </main>
    </>
  );
}
