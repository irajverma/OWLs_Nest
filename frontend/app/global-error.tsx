"use client";

import Link from "next/link";

interface GlobalErrorProps {
  error: Error & { digest?: string };
  reset: () => void;
}

export default function GlobalError({ error, reset }: GlobalErrorProps) {
  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          backgroundColor: "#F8F9F7",
          color: "#111815",
          fontFamily:
            'ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
          padding: "1.5rem",
        }}
      >
        <main
          role="alert"
          style={{
            width: "100%",
            maxWidth: "32rem",
            backgroundColor: "#ffffff",
            border: "1px solid #E3E7E2",
            borderRadius: "1rem",
            padding: "1.75rem",
            boxShadow: "0 1px 2px rgba(17, 24, 21, 0.05)",
          }}
        >
          <p
            style={{
              margin: "0 0 0.5rem 0",
              fontSize: "0.75rem",
              fontWeight: 700,
              letterSpacing: "0.08em",
              textTransform: "uppercase",
              color: "#0F4C3A",
            }}
          >
            OWL&apos;s Nest
          </p>
          <h1
            style={{
              margin: "0 0 0.75rem 0",
              fontSize: "1.25rem",
              fontWeight: 700,
            }}
          >
            Something went wrong
          </h1>
          <p
            style={{
              margin: "0 0 1.25rem 0",
              fontSize: "0.9375rem",
              lineHeight: 1.5,
              color: "#52605A",
            }}
          >
            The application encountered an unexpected error while rendering this page.
            {error.digest ? ` Reference ID: ${error.digest}.` : ""}
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem" }}>
            <button
              type="button"
              onClick={() => reset()}
              style={{
                cursor: "pointer",
                borderRadius: "0.5rem",
                border: "none",
                backgroundColor: "#0F4C3A",
                color: "#ffffff",
                padding: "0.55rem 1rem",
                fontSize: "0.875rem",
                fontWeight: 600,
              }}
            >
              Try again
            </button>
            <Link
              href="/"
              style={{
                display: "inline-flex",
                alignItems: "center",
                borderRadius: "0.5rem",
                border: "1px solid #E3E7E2",
                backgroundColor: "#ffffff",
                color: "#111815",
                padding: "0.55rem 1rem",
                fontSize: "0.875rem",
                fontWeight: 500,
                textDecoration: "none",
              }}
            >
              Return home
            </Link>
          </div>
        </main>
      </body>
    </html>
  );
}
