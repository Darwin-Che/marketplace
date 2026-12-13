import Image from "next/image";
import type { CurrentUser } from "@/lib/auth/client";

/** The user's Google photo, or their first initial when there is no photo. */
export function UserAvatar({
  user,
  size,
}: {
  user: Pick<CurrentUser, "name" | "avatar_url">;
  size: number;
}) {
  if (user.avatar_url) {
    return (
      <Image
        src={user.avatar_url}
        alt=""
        width={size}
        height={size}
        unoptimized
        referrerPolicy="no-referrer"
        className="shrink-0 rounded-full object-cover"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className="grid shrink-0 place-items-center rounded-full bg-accent font-semibold text-primary"
      style={{ width: size, height: size, fontSize: size * 0.45 }}
    >
      {user.name.charAt(0).toUpperCase()}
    </span>
  );
}
