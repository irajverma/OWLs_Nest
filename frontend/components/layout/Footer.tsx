export function Footer() {
  return (
    <footer className="mt-auto border-t border-border bg-muted/35">
      <div className="mx-auto flex max-w-4xl flex-col gap-2 px-4 py-5 text-xs text-muted-foreground sm:px-6">
        <p className="leading-relaxed">
          Product data sourced from Open Food Facts (ODbL 1.0 / DbCL 1.0; product
          images CC-BY-SA).
        </p>
        <p className="leading-relaxed">
          Crowdsourced records are not automatically manufacturer-verified. Missing
          or unknown nutrient and allergen information must never be treated as zero
          or allergen-free. Nutrition scoring is not enabled in this release.
        </p>
      </div>
    </footer>
  );
}
