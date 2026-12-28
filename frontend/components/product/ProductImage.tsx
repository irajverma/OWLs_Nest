"use client";

import { useState } from "react";
import { Package } from "lucide-react";
import { cn } from "cn";
import { isSafeHttpUrl } from "@/lib/urls";

interface ProductImageProps {
  imageUrl: string | null;
  thumbUrl: string | null;
  alt: string;
  size?: "sm" | "md";
  priority?: boolean;
  className?: string;
}

/**
 * Displays a product photo using a standard `<img>` element with
 * `referrerPolicy="no-referrer"`, falling back safely to the thumbnail URL and
 * finally an accessible icon placeholder without Next.js image proxying.
 */
export function ProductImage({
  imageUrl,
  thumbUrl,
  alt,
  size = "md",
  priority = false,
  className,
}: ProductImageProps) {
  const primary = isSafeHttpUrl(imageUrl) ? imageUrl : null;
  const fallback =
    isSafeHttpUrl(thumbUrl) && thumbUrl !== primary ? thumbUrl : null;

  const [useFallback, setUseFallback] = useState(false);
  const [failedAll, setFailedAll] = useState(false);

  const activeSrc = useFallback ? fallback : primary ?? fallback;
  const containerSize =
    size === "sm"
      ? "size-16 shrink-0 rounded-xl p-1.5"
      : "aspect-square w-full max-w-44 rounded-2xl p-2.5";

  if (!activeSrc || failedAll) {
    return (
      <div
        role="img"
        aria-label={`${alt} — no product image available`}
        className={cn(
          "flex flex-col items-center justify-center gap-1.5 border border-border bg-surface-subtle text-center text-muted-foreground",
          containerSize,
          className
        )}
      >
        <Package
          className={size === "sm" ? "size-5 stroke-[1.5]" : "size-8 stroke-[1.5]"}
          aria-hidden="true"
        />
        {size === "md" && (
          <span className="text-xs leading-tight">No product image</span>
        )}
      </div>
    );
  }

  return (
    <div
      className={cn(
        "flex items-center justify-center overflow-hidden border border-border bg-card shadow-2xs",
        containerSize,
        className
      )}
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- Explicit M1 requirement: standard <img> with no-referrer and no image proxy. */}
      <img
        src={activeSrc}
        alt={alt}
        loading={priority ? "eager" : "lazy"}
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
