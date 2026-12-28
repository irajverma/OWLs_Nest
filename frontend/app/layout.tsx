import type { Metadata } from "next";
import { Geist, Geist_Mono, Plus_Jakarta_Sans } from "next/font/google";
import { Footer } from "@/components/layout/Footer";
import { Header } from "@/components/layout/Header";
import { resolveSiteBaseUrl } from "@/lib/metadata";
import "./globals.css";

const plusJakarta = Plus_Jakarta_Sans({
  variable: "--font-plus-jakarta",
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
});

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const THEME_INIT_SCRIPT = `(() => {
  try {
    const saved = localStorage.getItem('owls-nest-theme');
    if (saved === 'dark') {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  } catch {}
})();`;

export const metadata: Metadata = {
  metadataBase: resolveSiteBaseUrl(),
  title: {
    default: "OWL's Nest — Packaged Food Nutrition & Allergen Lookup",
    template: "%s | OWL's Nest",
  },
  description:
    "Look up packaged food barcodes to inspect nutrition facts, ingredients, allergens, data freshness, and source provenance.",
  openGraph: {
    type: "website",
    siteName: "OWL's Nest",
    locale: "en_US",
    title: "OWL's Nest — Packaged Food Nutrition & Allergen Lookup",
    description:
      "Scan or search packaged food barcodes for a clear 0–10 nutrition rating, warnings, ingredients, and allergens.",
    images: [{ url: "/brand/icon-512.png", width: 512, height: 512, alt: "OWL's Nest" }],
  },
  twitter: {
    card: "summary",
    title: "OWL's Nest — Packaged Food Nutrition & Allergen Lookup",
    description:
      "Scan or search packaged food barcodes for a clear 0–10 nutrition rating, warnings, ingredients, and allergens.",
    images: ["/brand/icon-512.png"],
  },
  manifest: "/manifest.webmanifest",
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/brand/owls-nest-icon.svg", type: "image/svg+xml" },
      { url: "/brand/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/brand/favicon-16x16.png", sizes: "16x16", type: "image/png" },
    ],
    shortcut: "/favicon.ico",
    apple: [
      {
        url: "/brand/apple-touch-icon.png",
        sizes: "180x180",
        type: "image/png",
      },
    ],
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${plusJakarta.variable} ${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="flex min-h-full flex-col bg-background text-foreground selection:bg-accent selection:text-accent-foreground">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:border focus:border-border focus:bg-card focus:px-3.5 focus:py-2 focus:text-sm focus:font-medium focus:text-foreground focus:shadow-md focus:outline-none focus:ring-2 focus:ring-ring"
        >
          Skip to main content
        </a>
        <Header />
        <div id="main-content" tabIndex={-1} className="flex-1 outline-none">
          {children}
        </div>
        <Footer />
      </body>
    </html>
  );
}
