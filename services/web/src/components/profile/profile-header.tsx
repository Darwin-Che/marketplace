import { BadgeCheck, Star } from "lucide-react";
import { UserAvatar } from "@/components/auth/user-avatar";
import type { PublicProfile } from "@/lib/users";

const joinedFormat = new Intl.DateTimeFormat("en-US", {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

function ratingText({ rating_average, rating_count }: PublicProfile) {
  if (rating_average === null || rating_count === 0) return "No ratings yet";
  const noun = rating_count === 1 ? "rating" : "ratings";
  return `${rating_average.toFixed(1)} · ${rating_count} ${noun}`;
}

export function ProfileHeader({ profile }: { profile: PublicProfile }) {
  return (
    <header className="flex items-center gap-4">
      <UserAvatar user={profile} size={72} />
      <div className="min-w-0">
        <h1 className="flex flex-wrap items-center gap-x-2 gap-y-1 text-2xl font-bold tracking-tight sm:text-3xl">
          <span className="max-w-full truncate">{profile.name}</span>
          {profile.edu_verified && (
            <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-accent px-2 py-0.5 text-xs font-medium tracking-normal text-primary">
              <BadgeCheck size={14} aria-hidden="true" /> Verified student
            </span>
          )}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {profile.name !== profile.username && `@${profile.username} · `}
          Joined {joinedFormat.format(new Date(profile.created_at))}
        </p>
        <p className="mt-1 flex items-center gap-1.5 text-sm">
          <Star
            size={16}
            aria-hidden="true"
            className="text-muted-foreground"
          />
          {ratingText(profile)}
        </p>
      </div>
    </header>
  );
}
