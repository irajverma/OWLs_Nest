import Link from "next/link";
import { AlertTriangle, ArrowUpRight, ShieldAlert } from "lucide-react";
import { ProductImage } from "@/components/product/ProductImage";
import { Card, CardContent } from "@/components/ui/card";

interface SampleProductPreview {
  barcode: string;
  brand: string;
  name: string;
  quantityText: string | null;
  imageUrl: string;
  thumbUrl: string;
  highlights: readonly {
    label: string;
    value: string;
    tone?: "normal" | "warning" | "muted";
  }[];
  notice: string;
}

/**
 * Strictly factual previews verified directly from Open Food Facts / cached
 * records without fabricated grades, inferred claims, or health endorsements.
 */
const REAL_SAMPLE_PRODUCTS: readonly SampleProductPreview[] = [
  {
    barcode: "8901058003017",
    brand: "Maggi",
    name: "Pazzta Masala Penne",
    quantityText: "69.5 g",
    imageUrl:
      "https://images.openfoodfacts.org/images/products/890/105/800/3017/front_en.24.400.jpg",
    thumbUrl:
      "https://images.openfoodfacts.org/images/products/890/105/800/3017/front_en.24.100.jpg",
    highlights: [
      { label: "Calories / 100 g", value: "279 kcal" },
      { label: "Sugars", value: "6.9 g" },
      { label: "Salt", value: "2.01 g" },
    ],
    notice: "Contains Gluten & Milk · May contain traces of Mustard & Soy",
  },
  {
    barcode: "89080795",
    brand: "Maggi",
    name: "Maggi Masala Magic",
    quantityText: null,
    imageUrl:
      "https://images.openfoodfacts.org/images/products/000/008/908/0795/front_en.3.400.jpg",
    thumbUrl:
      "https://images.openfoodfacts.org/images/products/000/008/908/0795/front_en.3.100.jpg",
    highlights: [
      { label: "Calories / 100 g", value: "166 kcal" },
      { label: "Sugars", value: "13.5 g" },
      { label: "Salt & Sodium", value: "Conflict", tone: "warning" },
    ],
    notice: "Flags conflicting salt and sodium figures clearly",
  },
  {
    barcode: "8901414000056",
    brand: "Community listing",
    name: "Aloo Bhujia",
    quantityText: null,
    imageUrl:
      "https://images.openfoodfacts.org/images/products/890/141/400/0056/front_en.9.400.jpg",
    thumbUrl:
      "https://images.openfoodfacts.org/images/products/890/141/400/0056/front_en.9.100.jpg",
    highlights: [
      { label: "Calories / 100 g", value: "Check", tone: "warning" },
      { label: "Fat", value: "47.1 g" },
      { label: "Sugars", value: "0 g" },
    ],
    notice: "Shows calorie review & missing allergen warnings upfront",
  },
];

export function SampleProductCards() {
  return (
    <section aria-labelledby="sample-products-heading" className="space-y-4">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-bold tracking-wider text-primary uppercase">
            Sample Foods
          </p>
          <h2
            id="sample-products-heading"
            className="text-2xl font-extrabold tracking-tight text-foreground"
          >
            Explore Sample Product Reports
          </h2>
        </div>
        <p className="text-xs text-muted-foreground">
          Tap any product to see its rating, warnings, and ingredients.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {REAL_SAMPLE_PRODUCTS.map((item) => (
          <Link
            key={item.barcode}
            href={`/product/${encodeURIComponent(item.barcode)}`}
            className="group block min-w-0 rounded-2xl outline-none focus-visible:ring-3 focus-visible:ring-ring"
          >
            <Card className="flex h-full min-w-0 flex-col justify-between transition-all duration-200 group-hover:-translate-y-0.5 group-hover:border-primary/45 group-hover:shadow-md">
              <CardContent className="flex min-w-0 flex-1 flex-col gap-4 p-4 sm:p-5">
                <div className="flex items-start gap-3.5">
                  <ProductImage
                    imageUrl={item.imageUrl}
                    thumbUrl={item.thumbUrl}
                    alt={item.name}
                    size="sm"
                    priority
                    className="size-20 rounded-2xl bg-surface-subtle p-1.5"
                  />
                  <div className="min-w-0 flex-1 space-y-1">
                    <span className="block truncate text-[11px] font-bold tracking-wide text-primary uppercase">
                      {item.brand}
                    </span>
                    <h3 className="text-base font-bold leading-snug text-foreground group-hover:text-primary wrap-anywhere">
                      {item.name}
                    </h3>
                    <p className="font-mono text-[11px] text-muted-foreground tabular-nums">
                      {item.barcode}
                      {item.quantityText ? ` · ${item.quantityText}` : ""}
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  {item.highlights.map((stat) => (
                    <div
                      key={stat.label}
                      className="min-w-0 rounded-xl border border-border/70 bg-surface-subtle/75 px-2 py-2 text-center"
                    >
                      <span
                        className={`block font-mono text-xs font-bold tabular-nums wrap-anywhere ${
                          stat.tone === "warning"
                            ? "text-warning-fg"
                            : "text-foreground"
                        }`}
                      >
                        {stat.value}
                      </span>
                      <span className="mt-0.5 block text-[10px] text-muted-foreground">
                        {stat.label}
                      </span>
                    </div>
                  ))}
                </div>

                <div className="mt-auto flex min-w-0 items-center justify-between gap-2 border-t border-border/70 pt-3 text-xs">
                  <span className="flex min-w-0 flex-1 items-start gap-1.5 text-muted-foreground">
                    {item.highlights.some((h) => h.tone === "warning") ? (
                      <AlertTriangle
                        className="mt-0.5 size-3.5 shrink-0 text-warning-fg"
                        aria-hidden="true"
                      />
                    ) : (
                      <ShieldAlert
                        className="mt-0.5 size-3.5 shrink-0 text-primary"
                        aria-hidden="true"
                      />
                    )}
                    <span className="min-w-0 line-clamp-2 wrap-anywhere">{item.notice}</span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 font-semibold text-primary">
                    Inspect
                    <ArrowUpRight className="size-3.5" aria-hidden="true" />
                  </span>
                </div>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>
    </section>
  );
}
