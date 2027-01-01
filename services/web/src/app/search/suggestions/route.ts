import { getListingSuggestions } from "@/lib/listings";
import { searchQueryError } from "@/lib/listings/shared";

export async function GET(request: Request) {
  const query = new URL(request.url).searchParams.get("q")?.trim();
  const headers = { "Cache-Control": "no-store" };
  if (!query || searchQueryError(query)) {
    return Response.json([], { status: 422, headers });
  }

  try {
    return Response.json(await getListingSuggestions(query), { headers });
  } catch {
    return Response.json([], { status: 503, headers });
  }
}
