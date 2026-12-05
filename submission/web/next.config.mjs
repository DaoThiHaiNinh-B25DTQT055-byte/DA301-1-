/** @type {import('next').NextConfig} */
const apiTarget = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    // When NEXT_PUBLIC_API_BASE_URL is unset (local dev or proxied setup),
    // forward /api/* requests to the Python FastAPI server.
    if (process.env.NEXT_PUBLIC_API_BASE_URL) {
      return [];
    }
    return [
      {
        source: "/api/:path*",
        destination: `${apiTarget}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
