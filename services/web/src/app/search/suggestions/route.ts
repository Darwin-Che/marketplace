import { getListingSuggestions } from "@/lib/listings";
import { SEARCH_QUERY_LIMIT } from "@/lib/listings/shared";

export async function GET(request: Request) {
  const query = new URL(request.url).searchParams.get("q")?.trim();
  const headers = { "Cache-Control": "no-store" };
  if (
    !query ||
    query.includes("\0") ||
    Array.from(query).length > SEARCH_QUERY_LIMIT
  ) {
    return Response.json([], { status: 422, headers });
  }

  try {
    return Response.json(await getListingSuggestions(query), { headers });
  } catch {
    return Response.json([], { status: 503, headers });
  }
}
