import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    const rawBackendUrl = (
      process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:5000"
    ).replace(/\/$/, "");
    const backendUrl =
      rawBackendUrl.startsWith("http://") || rawBackendUrl.startsWith("https://")
        ? rawBackendUrl
        : `http://${rawBackendUrl}`;
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
