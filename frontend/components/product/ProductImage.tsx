"use client";

import { useState } from "react";
import { Package } from "lucide-react";
import { isSafeHttpUrl } from "@/lib/urls";

interface ProductImageProps {
  imageUrl: string | null;
  thumbUrl: string | null;
  alt: string;
}

/**
 * Displays a product photo using a standard `<img>` element with
 * `referrerPolicy="no-referrer"`, falling back safely to the thumbnail URL and
 * finally an accessible icon placeholder without Next.js image proxying.
 */
export function ProductImage({ imageUrl, thumbUrl, alt }: ProductImageProps) {
  const primary = isSafeHttpUrl(imageUrl) ? imageUrl : null;
  const fallback =
    isSafeHttpUrl(thumbUrl) && thumbUrl !== primary ? thumbUrl : null;

  const [useFallback, setUseFallback] = useState(false);
  const [failedAll, setFailedAll] = useState(false);

  const activeSrc = useFallback ? fallback : primary ?? fallback;

  if (!activeSrc || failedAll) {
    return (
      <div
        role="img"
        aria-label={`${alt} — no product image available`}
        className="flex aspect-square w-full max-w-44 flex-col items-center justify-center gap-2 rounded-xl border border-border bg-muted/40 p-4 text-center text-muted-foreground"
      >
        <Package className="size-8 stroke-[1.5]" aria-hidden="true" />
        <span className="text-xs leading-tight">No product image</span>
      </div>
    );
  }

  return (
    <div className="flex aspect-square w-full max-w-44 items-center justify-center overflow-hidden rounded-xl border border-border bg-muted/20 p-2">
      {/* eslint-disable-next-line @next/next/no-img-element -- Explicit M1 requirement: standard <img> with no-referrer and no image proxy. */}
      <img
        src={activeSrc}
        alt={alt}
        loading="lazy"
        referrerPolicy="no-referrer"
        className="max-h-full max-w-full rounded-lg object-contain"
        onError={() => {
          if (!useFallback && fallback !== null && activeSrc === primary) {
            setUseFallback(true);
            return;
          }
          setFailedAll(true);
        }}
      />
    </div>
  );
}
