"use client";

import { startTransition, useEffect, useState } from "react";
import { formatTimeAgo } from "@/lib/utils";

export function RelativeTime({ dateTime }: { dateTime: string }) {
  const [now, setNow] = useState<number | null>(null);

  useEffect(() => {
    const tick = () => startTransition(() => setNow(Date.now()));
    tick();
    const interval = setInterval(tick, 60_000);
    return () => clearInterval(interval);
  }, []);

  return (
    <time
      dateTime={dateTime}
      title={dateTime}
      className="shrink-0 whitespace-nowrap"
    >
      {now === null ? dateTime.slice(0, 10) : formatTimeAgo(dateTime, now)}
    </time>
  );
}
