"use client";

import { ImageOff } from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";

const MAX_THUMBNAILS = 5;

/**
 * The item's photos: one large image, thumbnails to switch between photos,
 * and a full-size view when the large image is clicked. A listing with no
 * photos shows "No image".
 */
export function ListingGallery({
  images,
  title,
}: {
  images: string[];
  title: string;
}) {
  const [selected, setSelected] = useState(0);
  const [broken, setBroken] = useState<string[]>([]);
  const current = images[selected] ?? images[0];
  const currentBroken = !current || broken.includes(current);

  function markBroken(url: string) {
    setBroken((urls) => (urls.includes(url) ? urls : [...urls, url]));
  }

  return (
    <div>
      <Dialog>
        {currentBroken ? (
          <div className="grid aspect-square place-items-center rounded-2xl bg-secondary text-muted-foreground">
            <span className="flex flex-col items-center gap-2 text-sm">
              <ImageOff size={32} aria-hidden="true" />
              {images.length === 0 ? "No image" : "Image unavailable"}
            </span>
          </div>
        ) : (
          <DialogTrigger
            aria-label={`View photo ${selected + 1} of ${title} full size`}
            className="relative block aspect-square w-full cursor-zoom-in overflow-hidden rounded-2xl bg-secondary outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Image
              src={current}
              alt={title}
              fill
              sizes="(min-width: 1024px) 540px, 100vw"
              unoptimized
              onError={() => markBroken(current)}
              className="object-cover"
            />
          </DialogTrigger>
        )}
        <DialogContent className="sm:max-w-3xl">
          <DialogTitle className="pr-8">{title}</DialogTitle>
          <DialogDescription>
            Photo {selected + 1} of {images.length}
          </DialogDescription>
          {current && (
            <div className="relative h-[70dvh]">
              <Image
                src={current}
                alt={title}
                fill
                sizes="(min-width: 768px) 720px, 90vw"
                unoptimized
                className="object-contain"
              />
            </div>
          )}
        </DialogContent>
      </Dialog>

      {images.length > 1 && (
        <ul aria-label="Photos" className="mt-3 flex gap-2">
          {images.slice(0, MAX_THUMBNAILS).map((url, index) => (
            <li key={`${index}-${url}`} className="w-16 sm:w-20">
              <button
                type="button"
                onClick={() => setSelected(index)}
                aria-label={`Show photo ${index + 1}`}
                aria-current={index === selected ? "true" : undefined}
                className={`relative block aspect-square w-full overflow-hidden rounded-lg border-2 bg-secondary outline-none focus-visible:ring-2 focus-visible:ring-ring ${index === selected ? "border-primary" : "border-transparent"}`}
              >
                {broken.includes(url) ? (
                  <span className="grid size-full place-items-center text-muted-foreground">
                    <ImageOff size={18} aria-hidden="true" />
                  </span>
                ) : (
                  <Image
                    src={url}
                    alt=""
                    fill
                    sizes="80px"
                    unoptimized
                    onError={() => markBroken(url)}
                    className="object-cover"
                  />
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
