import type { NextConfig } from "next";

const BACKEND = process.env.BACKEND_URL || "http://127.0.0.1:5001";

const nextConfig: NextConfig = {
  // Same-origin proxy: the browser only ever talks to /api, so no CORS in the
  // client and SSE streams pass straight through to Flask.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
  },
};

export default nextConfig;
