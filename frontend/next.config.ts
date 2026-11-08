import type { NextConfig } from "next";

// The browser talks only to this origin; /api is proxied to FastAPI so no CORS setup is needed.
const apiUrl = process.env.PORTAL_API_URL ?? "http://127.0.0.1:8000";
const issuerOrigin = new URL(
  process.env.NEXT_PUBLIC_OIDC_ISSUER_URL ?? "http://localhost:8080/realms/siber-portal",
).origin;
const dev = process.env.NODE_ENV !== "production";

// The access token lives in sessionStorage, so XSS is the main threat: scripts only from
// this origin, network only to this origin (/api) and Keycloak (token refresh, discovery).
// Next.js injects inline bootstrap scripts, and dev mode needs eval for fast refresh.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  // Spoken answers are played from blob: URLs created from the /api response.
  "media-src 'self' blob:",
  "font-src 'self'",
  `connect-src 'self' ${issuerOrigin}${dev ? " ws:" : ""}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
];

const nextConfig: NextConfig = {
  cacheComponents: true,
  experimental: {
    // The /api proxy gives up after 30 s by default; a tutor answer from the local
    // fallback model can take 30-90 s (TUTOR_PROVIDER_TIMEOUT_SECONDS).
    proxyTimeout: 300_000,
  },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  // A course opens on its only real screen until the demo screens are approved.
  async redirects() {
    return [
      { source: "/ders/:courseId", destination: "/ders/:courseId/tutor", permanent: false },
      { source: "/hoca/:courseId", destination: "/hoca/:courseId/ogrenciler", permanent: false },
    ];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
