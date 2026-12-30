import { cn } from "cn";

/*
 * Option B vectorization derived from the supplied OWL'S NEST mark.
 * NOTE: Commercial usage rights for the underlying original artwork have not
 * been confirmed yet; retain provenance caution before commercial publication.
 * Shared symbols live in /brand/owls-nest-sprite.v1.svg using currentColor for
 * adaptive ink (#14564A light / #F5F7EF dark) and #D98260 for apricot accents.
 */

const BRAND_SPRITE_PATH = "/brand/owls-nest-sprite.v1.svg";

type BrandVariant = "adaptive" | "light" | "dark";

interface OwlMarkProps {
  className?: string;
  variant?: BrandVariant;
}

function resolveInkTextClass(variant: BrandVariant): string {
  if (variant === "light") {
    return "text-[#14564A]";
  }
  if (variant === "dark") {
    return "text-[#F5F7EF]";
  }
  return "text-[#14564A] dark:text-[#F5F7EF]";
}

/**
 * Standalone OWL's Nest emblem (Jade & Apricot palette).
 */
export function OwlMark({ className, variant = "adaptive" }: OwlMarkProps) {
  return (
    <svg
      viewBox="0 0 640 556"
      fill="none"
      aria-hidden="true"
      className={cn("h-8 w-auto", resolveInkTextClass(variant), className)}
    >
      <use href={`${BRAND_SPRITE_PATH}#owl-emblem`} width={640} height={556} />
    </svg>
  );
}

/**
 * Horizontal header lockup: OWL's Nest emblem paired with stacked OWL's / NEST wordmark.
 */
export function OwlsNestHorizontalLogo({
  className,
  variant = "adaptive",
}: OwlMarkProps) {
  return (
    <svg
      viewBox="0 0 1400 556"
      fill="none"
      role="img"
      aria-label="OWL's NEST"
      className={cn("h-9 w-auto", resolveInkTextClass(variant), className)}
    >
      <use href={`${BRAND_SPRITE_PATH}#owl-emblem`} width={640} height={556} />
      <use
        href={`${BRAND_SPRITE_PATH}#wordmark-left`}
        width={1400}
        height={556}
      />
    </svg>
  );
}

/**
 * Stacked brand lockup: OWL's Nest emblem centered above OWL's / NEST wordmark.
 */
export function OwlsNestStackedLogo({
  className,
  variant = "adaptive",
}: OwlMarkProps) {
  return (
    <svg
      viewBox="0 0 640 796"
      fill="none"
      role="img"
      aria-label="OWL's NEST"
      className={cn("h-20 w-auto", resolveInkTextClass(variant), className)}
    >
      <use href={`${BRAND_SPRITE_PATH}#owl-emblem`} width={640} height={556} />
      <use
        href={`${BRAND_SPRITE_PATH}#wordmark-centered`}
        width={640}
        height={796}
      />
    </svg>
  );
}
