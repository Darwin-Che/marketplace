import { io } from "next/cache";
import { Suspense } from "react";
import { RelativeTimeClient } from "@/components/marketplace/relative-time-client";

export function RelativeTime({ dateTime }: { dateTime: string }) {
  return (
    <Suspense
      fallback={
        <span aria-hidden="true" className="inline-block w-[3ch] shrink-0" />
      }
    >
      <RequestRelativeTime dateTime={dateTime} />
    </Suspense>
  );
}

async function RequestRelativeTime({ dateTime }: { dateTime: string }) {
  // Capture the clock per request, rather than baking it into the static shell.
  // await io() tells Next.js to perform this work at request time. That prevents the current time from being captured during the build and becoming stale.
  await io();
  // eslint-disable-next-line react-hooks/purity -- Request-time value shared with the browser for hydration.
  const initialNow = Date.now();
  return <RelativeTimeClient dateTime={dateTime} initialNow={initialNow} />;
}
