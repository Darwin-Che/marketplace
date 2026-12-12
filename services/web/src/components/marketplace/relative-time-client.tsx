"use client";

import { startTransition, useEffect, useState } from "react";
import { formatTimeAgo } from "@/lib/utils";

export function RelativeTimeClient({
  dateTime,
  initialNow,
}: {
  dateTime: string;
  initialNow: number;
}) {
  const [now, setNow] = useState(initialNow);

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
      {formatTimeAgo(dateTime, now)}
    </time>
  );
}
