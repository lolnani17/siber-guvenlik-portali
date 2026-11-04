import type { NextConfig } from "next";

// The browser talks only to this origin; /api is proxied to FastAPI so no CORS setup is needed.
const apiUrl = process.env.PORTAL_API_URL ?? "http://127.0.0.1:8000";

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
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
