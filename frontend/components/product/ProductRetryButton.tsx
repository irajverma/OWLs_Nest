"use client";

import { useTransition } from "react";
import { useRouter } from "next/navigation";
import { RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";

/**
 * Triggers a fresh server render of the current `/product/[barcode]` route.
 */
export function ProductRetryButton() {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  return (
    <Button
      type="button"
      variant="outline"
      size="lg"
      className="h-10 gap-2 px-4"
      disabled={isPending}
      onClick={() => {
        startTransition(() => {
          router.refresh();
        });
      }}
    >
      <RotateCw
        className={isPending ? "size-4 animate-spin" : "size-4"}
        aria-hidden="true"
      />
      {isPending ? "Retrying..." : "Try again"}
    </Button>
  );
}
