export type User = {
  id: string;
  name: string;
};

/**
 * Pickup mode doesn't have a max distance limit, so we set it to null.
 * Dropoff and delivery modes have a max distance limit.
 */
export type Logistics = {
  method: "pickup" | "dropoff" | "delivery";
  max_distance_km: number | null;
};

/**
 * label: "New York, NY, 10001"
 * state_code: "NY"
 * city: "New York"
 * postal_code: "10001"
 * Here postal_code can be null.
 */
export type region = {
  id: string;
  label: string;
  state_code: string;
  city: string;
  postal_code: string | null;
};

/**
 * Available is the common public listing.
 * Hidden is temporary hiding a listing, but it is still shown on publish management portal.
 * Sold is a listing that has been sold, it is still shown on publish management portal.
 * Archived listings remain visible in the publisher's management portal.
 */
export type ListingStatus = "available" | "hidden" | "sold" | "archived";

/**
 * The full information from a Listing
 * title: "Best Bike"
 * description: "A great bike for sale"
 * cover_image: "https://example.com/bike.jpg"
 * images: ["https://example.com/bike1.jpg", "https://example.com/bike2.jpg"]
 * price: 100.20
 * quantity: 1
 * logistics: [{ method: "pickup", max_distance_km: null }, { method: "delivery", max_distance_km: 10 }]
 * region: { id: "1", label: "New York, NY, 10001", state_code: "NY", city: "New York", postal_code: "10001" }
 * created_at: "2026-12-01T12:00:00Z"
 * updated_at: "2026-12-02T12:00:00Z"
 */
export type Listing = {
  id: string;
  status: ListingStatus;
  title: string;
  description: string | null;
  publisher: User;
  cover_image: string;
  images: string[];
  price: number;
  quantity: number;
  logistics: Logistics[];
  region: region;
  created_at: string;
  updated_at: string;
};

export type ListingsResponse = {
  items: Listing[];
  total: number;
  limit: number;
  offset: number;
};

export type EditableListing = Listing & { image_ids: string[] };
