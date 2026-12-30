"use client";

import { useEffect, useRef, useState } from "react";
import { Package } from "lucide-react";
import { cn } from "cn";
import {
  advanceProductImageOnError,
  INITIAL_PRODUCT_IMAGE_LOAD_STATE,
  resolveProductImageRender,
  type ProductImageLoadState,
} from "@/lib/product-view";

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
 * Failure state is keyed to the active URL pair so slot changes reset cleanly,
 * and pre-hydration image failures (`complete && naturalWidth === 0`) recover cleanly.
 */
export function ProductImage({
  imageUrl,
  thumbUrl,
  alt,
  size = "md",
  priority = false,
  className,
}: ProductImageProps) {
  const imgRef = useRef<HTMLImageElement | null>(null);
  const [loadState, setLoadState] = useState<ProductImageLoadState>(
    INITIAL_PRODUCT_IMAGE_LOAD_STATE
  );

  const { activeSrc, failedAll } = resolveProductImageRender(
    imageUrl,
    thumbUrl,
    loadState
  );

  useEffect(() => {
    const img = imgRef.current;
    if (!img || failedAll || !activeSrc) {
      return;
    }
    if (img.complete && img.naturalWidth === 0) {
      const frameId = requestAnimationFrame(() => {
        setLoadState((prev) =>
          advanceProductImageOnError(imageUrl, thumbUrl, prev)
        );
      });
      return () => cancelAnimationFrame(frameId);
    }
  }, [activeSrc, failedAll, imageUrl, thumbUrl]);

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
        ref={imgRef}
        src={activeSrc}
        alt={alt}
        loading={priority ? "eager" : "lazy"}
        decoding="async"
        referrerPolicy="no-referrer"
        className="max-h-full max-w-full rounded-lg object-contain"
        onError={() => {
          setLoadState((prev) =>
            advanceProductImageOnError(imageUrl, thumbUrl, prev)
          );
        }}
      />
    </div>
  );
}
