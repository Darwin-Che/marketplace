import type { ListingImage } from "./publish-listing.ts";

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

async function post(
  path: string,
  body: object | undefined,
  signal: AbortSignal,
) {
  const response = await fetch(`/api${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.any([signal, AbortSignal.timeout(100_000)]),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(
      response.status === 401
        ? "Sign in to upload images."
        : typeof error?.detail === "string"
          ? error.detail
          : "The image could not be uploaded. Please retry.",
    );
  }
  return response.json();
}

function putFile(
  url: string,
  headers: Record<string, string>,
  file: File,
  onProgress: (progress: number) => void,
  signal: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const abort = () => request.abort();
    const done = (error?: Error) => {
      signal.removeEventListener("abort", abort);
      if (error) reject(error);
      else resolve();
    };
    request.open("PUT", url);
    request.timeout = 120_000;
    for (const [name, value] of Object.entries(headers))
      request.setRequestHeader(name, value);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable)
        onProgress(Math.round((event.loaded / event.total) * 100));
    };
    // 412 can mean a previous upload succeeded before its response was lost.
    // Completion still verifies the owned object and exact file size.
    request.onload = () =>
      done(
        (request.status >= 200 && request.status < 300) ||
          request.status === 412
          ? undefined
          : new Error("The image upload failed. Please retry."),
      );
    request.onerror = () =>
      done(new Error("The upload connection failed. Please retry."));
    request.ontimeout = () =>
      done(new Error("The upload timed out. Please retry."));
    request.onabort = () =>
      done(new DOMException("Upload cancelled", "AbortError"));
    if (signal.aborted) {
      reject(new DOMException("Upload cancelled", "AbortError"));
      return;
    }
    signal.addEventListener("abort", abort, { once: true });
    request.send(file);
  });
}

export async function uploadImage(
  image: ListingImage,
  onChange: (image: ListingImage) => void,
  signal: AbortSignal,
): Promise<void> {
  let current: ListingImage = { ...image, error: undefined };
  const change = (patch: Partial<ListingImage>) => {
    current = { ...current, ...patch };
    onChange(current);
  };
  try {
    if (!current.file) throw new Error("Select this image again.");
    if (!current.uploaded) {
      change({ status: "uploading", progress: 0 });
      const ticket = await post(
        "/assets",
        { upload_id: current.id, size: current.file.size },
        signal,
      );
      if (
        typeof ticket.id !== "string" ||
        !["pending", "ready"].includes(ticket.status)
      )
        throw new Error("Invalid image upload response.");
      change({ assetId: ticket.id });
      if (ticket.status !== "ready") {
        if (
          typeof ticket.upload_url !== "string" ||
          !ticket.headers ||
          typeof ticket.headers !== "object"
        )
          throw new Error("Invalid image upload URL.");
        await putFile(
          ticket.upload_url,
          ticket.headers,
          current.file,
          (progress) => change({ progress }),
          signal,
        );
      }
      change({ uploaded: true, progress: 100 });
    }
    change({ status: "processing" });
    const ready = await post(
      `/assets/${encodeURIComponent(current.assetId!)}/complete`,
      undefined,
      signal,
    );
    if (ready.id !== current.assetId || ready.status !== "ready")
      throw new Error("Invalid image completion response.");
    change({ status: "ready", error: undefined });
  } catch (error) {
    if (signal.aborted) return;
    change({
      status: "failed",
      error:
        error instanceof Error
          ? error.message
          : "Image upload failed. Please retry.",
    });
  }
}

export async function uploadImages(
  images: ListingImage[],
  onChange: (image: ListingImage) => void,
  signal: AbortSignal,
) {
  let next = 0;
  async function worker() {
    while (!signal.aborted && next < images.length) {
      const image = images[next++];
      await uploadImage(image, onChange, signal);
    }
  }
  await Promise.all(Array.from({ length: Math.min(2, images.length) }, worker));
}
