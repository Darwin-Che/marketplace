/**
 * Where to go after signing in, taken from the "?next=" query parameter.
 * Only paths inside this site are allowed, such as "/listings/chair".
 * Full URLs and "//other-site.com" fall back to the home page, so a crafted
 * sign-in link cannot send people to another website.
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/")) return "/";
  if (raw.startsWith("//") || raw.startsWith("/\\")) return "/";
  if (raw === "/signin" || raw.startsWith("/signin?")) return "/";
  return raw;
}
