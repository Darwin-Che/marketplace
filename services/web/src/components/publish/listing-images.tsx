"use client";

import Image from "next/image";
import { GripVertical, Plus, X } from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type Dispatch,
  type PointerEvent,
  type SetStateAction,
} from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  MAX_LISTING_IMAGES,
  moveImage,
  type ListingImage,
} from "@/lib/publish-listing";
import { MAX_UPLOAD_BYTES, uploadImages } from "@/lib/upload-images";

type Props = {
  images: ListingImage[];
  onChange: Dispatch<SetStateAction<ListingImage[]>>;
  onBusyChange: (busy: boolean) => void;
  disabled?: boolean;
  error?: string;
};

export function ListingImages({
  images,
  onChange,
  onBusyChange,
  disabled = false,
  error,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const ownedUrls = useRef(new Set<string>());
  const pendingUrls = useRef(new Set<string>());
  const mounted = useRef(false);
  const controller = useRef<AbortController | null>(null);
  const busy = useRef(false);
  const dragId = useRef<string | null>(null);
  const pointer = useRef<{
    id: string;
    x: number;
    y: number;
    active: boolean;
  } | null>(null);
  const [adding, setAdding] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [previewId, setPreviewId] = useState<string | null>(null);
  const [draggedId, setDraggedId] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const preview = images.find(({ id }) => id === previewId);
  const locked = disabled || adding;

  useEffect(() => {
    mounted.current = true;
    const owned = ownedUrls.current;
    const pending = pendingUrls.current;
    return () => {
      mounted.current = false;
      controller.current?.abort();
      for (const url of [...owned, ...pending]) URL.revokeObjectURL(url);
      owned.clear();
      pending.clear();
    };
  }, []);

  useEffect(() => {
    const used = new Set(images.map(({ url }) => url));
    for (const url of ownedUrls.current) {
      if (!used.has(url)) {
        URL.revokeObjectURL(url);
        ownedUrls.current.delete(url);
      }
    }
  }, [images]);

  async function addImages(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!files.length || busy.current || disabled) return;
    busy.current = true;
    setAdding(true);
    onBusyChange(true);
    setUploadError("");
    const available = MAX_LISTING_IMAGES - images.length;
    const notes: string[] =
      files.length > available
        ? ["Only 5 images are allowed. Extra files were skipped."]
        : [];

    try {
      const results = await Promise.all(
        files.slice(0, available).map(async (file) => {
          if (file.type && !file.type.startsWith("image/")) {
            notes.push(`${file.name} is not an image.`);
            return null;
          }
          if (!file.size || file.size > MAX_UPLOAD_BYTES) {
            notes.push(`${file.name} must be between 1 byte and 10 MB.`);
            return null;
          }
          const url = URL.createObjectURL(file);
          pendingUrls.current.add(url);
          try {
            const image = new window.Image();
            image.src = url;
            await image.decode();
            return {
              id: crypto.randomUUID(),
              url,
              name: file.name,
              file,
              status: "queued" as const,
              progress: 0,
            };
          } catch {
            notes.push(
              `${file.name} could not be opened. Try a JPG, PNG, or WebP image.`,
            );
            URL.revokeObjectURL(url);
            pendingUrls.current.delete(url);
            return null;
          }
        }),
      );
      if (!mounted.current) return;
      const valid = results.filter((image) => image !== null);
      for (const image of valid) {
        pendingUrls.current.delete(image.url);
        ownedUrls.current.add(image.url);
      }
      onChange((current) =>
        [...current, ...valid].slice(0, MAX_LISTING_IMAGES),
      );
      setUploadError(notes.join(" "));
      setAnnouncement(
        `${valid.length} image${valid.length === 1 ? "" : "s"} added.`,
      );
      controller.current = new AbortController();
      await uploadImages(valid, updateImage, controller.current.signal);
    } catch {
      if (mounted.current)
        setUploadError("The images could not be added. Please try again.");
      for (const url of pendingUrls.current) URL.revokeObjectURL(url);
      pendingUrls.current.clear();
    } finally {
      busy.current = false;
      if (mounted.current) {
        setAdding(false);
        onBusyChange(false);
      }
    }
  }

  function updateImage(image: ListingImage) {
    if (mounted.current)
      onChange((current) =>
        current.map((item) => (item.id === image.id ? image : item)),
      );
  }

  async function retryImage(image: ListingImage) {
    if (busy.current || disabled) return;
    busy.current = true;
    setAdding(true);
    onBusyChange(true);
    controller.current = new AbortController();
    try {
      await uploadImages([image], updateImage, controller.current.signal);
    } finally {
      busy.current = false;
      if (mounted.current) {
        setAdding(false);
        onBusyChange(false);
      }
    }
  }

  function reorder(id: string, targetId: string) {
    if (locked || id === targetId) return;
    onChange((current) => moveImage(current, id, targetId));
    setAnnouncement("Image order updated. The first image is the cover.");
  }

  function startPointer(event: PointerEvent<HTMLButtonElement>, id: string) {
    if (locked || event.button !== 0) return;
    event.preventDefault();
    pointer.current = { id, x: event.clientX, y: event.clientY, active: false };
    listRef.current?.setPointerCapture(event.pointerId);
    event.currentTarget.focus();
  }

  function movePointer(event: PointerEvent<HTMLUListElement>) {
    const session = pointer.current;
    if (!session || locked) return;
    if (
      !session.active &&
      Math.hypot(event.clientX - session.x, event.clientY - session.y) < 6
    )
      return;
    session.active = true;
    setDraggedId(session.id);
    const list = event.currentTarget;
    const bounds = list.getBoundingClientRect();
    if (event.clientX < bounds.left + 32) list.scrollLeft -= 16;
    else if (event.clientX > bounds.right - 32) list.scrollLeft += 16;
    const targetId = document
      .elementFromPoint(event.clientX, event.clientY)
      ?.closest("[data-image-id]")
      ?.getAttribute("data-image-id");
    if (targetId) reorder(session.id, targetId);
  }

  function endPointer() {
    pointer.current = null;
    setDraggedId(null);
  }

  return (
    <div
      data-image-field
      tabIndex={-1}
      aria-invalid={!!error}
      aria-describedby={error ? "images-error" : "image-instructions"}
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-sm font-semibold">
          Images{" "}
          <span className="font-normal text-muted-foreground">(optional)</span>
        </h2>
        <span className="text-xs text-muted-foreground">
          {images.length} / {MAX_LISTING_IMAGES}
        </span>
      </div>
      <p
        id="image-instructions"
        className="mt-2 text-xs leading-relaxed text-muted-foreground"
      >
        The first image is your cover. Drag images or their handles to reorder.
        You can also focus a handle and use the arrow keys.
      </p>
      <input
        ref={inputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        onChange={addImages}
        className="sr-only"
        aria-label="Choose listing images"
        aria-invalid={!!error}
        aria-describedby={error ? "images-error" : "image-instructions"}
        disabled={locked || images.length >= MAX_LISTING_IMAGES}
      />
      <Dialog
        open={!!preview}
        onOpenChange={(open) => {
          if (!open) setPreviewId(null);
        }}
      >
        <ul
          ref={listRef}
          aria-label="Listing images"
          onPointerMove={movePointer}
          onPointerUp={endPointer}
          onPointerCancel={endPointer}
          onLostPointerCapture={endPointer}
          className="flex flex-wrap gap-3 px-1 py-4 sm:flex-nowrap sm:overflow-x-auto"
        >
          {images.map((image, index) => (
            <li
              key={image.id}
              data-image-id={image.id}
              draggable={!locked}
              onDragStart={(event) => {
                if (locked) {
                  event.preventDefault();
                  return;
                }
                dragId.current = image.id;
                event.dataTransfer.effectAllowed = "move";
                event.dataTransfer.setData("text/plain", image.id);
                setDraggedId(image.id);
              }}
              onDragOver={(event) => {
                if (!locked && dragId.current) {
                  event.preventDefault();
                  event.dataTransfer.dropEffect = "move";
                }
              }}
              onDrop={(event) => {
                event.preventDefault();
                if (dragId.current) reorder(dragId.current, image.id);
                dragId.current = null;
                setDraggedId(null);
              }}
              onDragEnd={() => {
                dragId.current = null;
                setDraggedId(null);
              }}
              className={`relative w-28 shrink-0 rounded-xl ${draggedId === image.id ? "opacity-50 ring-2 ring-primary" : ""}`}
            >
              <div className="relative">
                <DialogTrigger
                  disabled={locked}
                  onClick={() => setPreviewId(image.id)}
                  className={`relative block aspect-square w-full overflow-hidden rounded-xl border bg-secondary outline-none focus-visible:ring-2 focus-visible:ring-ring ${index === 0 ? "border-primary" : "border-border"}`}
                  aria-label={`View image ${index + 1}: ${image.name}${index === 0 ? ", cover image" : ""}`}
                >
                  <Image
                    src={image.url}
                    alt={image.name}
                    fill
                    sizes="112px"
                    unoptimized
                    draggable={false}
                    className="object-cover"
                  />
                </DialogTrigger>
                <button
                  type="button"
                  disabled={locked}
                  onClick={() => {
                    onChange((current) =>
                      current.filter(({ id }) => id !== image.id),
                    );
                    setUploadError("");
                    setAnnouncement(
                      `Image ${index + 1} removed. The first remaining image is the cover.`,
                    );
                  }}
                  aria-label={`Delete image ${index + 1}: ${image.name}`}
                  className="absolute right-0 top-0 z-10 grid size-11 place-items-center rounded-tr-xl text-white disabled:opacity-50"
                >
                  <span className="grid size-6 place-items-center rounded-full bg-red-600 shadow-sm">
                    <X size={16} aria-hidden="true" />
                  </span>
                </button>
                <button
                  type="button"
                  disabled={locked}
                  onPointerDown={(event) => startPointer(event, image.id)}
                  onKeyDown={(event) => {
                    const target =
                      event.key === "ArrowLeft"
                        ? index - 1
                        : event.key === "ArrowRight"
                          ? index + 1
                          : event.key === "Home"
                            ? 0
                            : event.key === "End"
                              ? images.length - 1
                              : -1;
                    if (target >= 0 && target < images.length) {
                      event.preventDefault();
                      reorder(image.id, images[target].id);
                    }
                  }}
                  aria-label={`Reorder image ${index + 1}: ${image.name}`}
                  aria-describedby="image-instructions"
                  className="absolute bottom-0 left-0 z-10 grid size-11 touch-none cursor-grab place-items-center rounded-bl-xl text-white outline-none focus-visible:ring-2 focus-visible:ring-ring active:cursor-grabbing"
                >
                  <span className="grid size-7 place-items-center rounded bg-black/65">
                    <GripVertical size={18} aria-hidden="true" />
                  </span>
                </button>
                {index === 0 && (
                  <span className="pointer-events-none absolute bottom-2 right-2 rounded bg-primary px-1.5 py-1 text-[10px] font-semibold text-primary-foreground">
                    Cover
                  </span>
                )}
              </div>
              <p role="status" className="mt-1 text-xs text-muted-foreground">
                {image.status === "uploading"
                  ? `Uploading ${image.progress ?? 0}%`
                  : image.status === "processing"
                    ? "Processing…"
                    : image.status === "ready"
                      ? "Ready"
                      : image.status === "failed"
                        ? image.error
                        : "Queued"}
              </p>
              {image.status === "failed" && (
                <button
                  type="button"
                  disabled={locked}
                  onClick={() => retryImage(image)}
                  className="mt-1 min-h-8 text-xs font-semibold text-primary underline disabled:opacity-50"
                >
                  Retry
                </button>
              )}
            </li>
          ))}
          <li className="w-28 shrink-0">
            <button
              type="button"
              data-add-images
              disabled={locked || images.length >= MAX_LISTING_IMAGES}
              onClick={() => inputRef.current?.click()}
              aria-label="Add images"
              aria-describedby={error ? "images-error" : "image-instructions"}
              className={`flex aspect-square w-full flex-col items-center justify-center gap-2 rounded-xl border border-dashed bg-muted/40 text-sm text-muted-foreground outline-none hover:border-primary hover:text-primary focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50 ${error ? "border-destructive" : "border-input"}`}
            >
              <Plus size={24} aria-hidden="true" />
              <span>{adding ? "Uploading…" : "Add images"}</span>
            </button>
          </li>
        </ul>
        <DialogContent className="sm:max-w-3xl">
          <DialogTitle className="pr-8">Image preview</DialogTitle>
          <DialogDescription className="break-all">
            {preview?.name}
          </DialogDescription>
          {preview && (
            <div className="relative h-[60dvh]">
              <Image
                src={preview.url}
                alt={preview.name}
                fill
                sizes="(min-width: 768px) 720px, 90vw"
                unoptimized
                className="object-contain"
              />
            </div>
          )}
        </DialogContent>
      </Dialog>
      {error && (
        <p id="images-error" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {uploadError && (
        <p role="alert" className="text-sm text-destructive">
          {uploadError}
        </p>
      )}
      <p aria-live="polite" className="sr-only">
        {announcement}
      </p>
    </div>
  );
}
