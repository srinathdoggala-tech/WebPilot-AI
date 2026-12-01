import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  async rewrites() {
    const localBackend = process.env.BACKEND_INTERNAL_URL || (process.env.NODE_ENV === 'development' ? 'http://127.0.0.1:8000' : '');
    if (!localBackend) {
      return [];
    }
    const base = localBackend.replace(/\/$/, '');
    return [
      { source: '/api/:path*', destination: `${base}/api/:path*` },
      { source: '/health', destination: `${base}/health` },
      { source: '/docs', destination: `${base}/docs` },
      { source: '/openapi.json', destination: `${base}/openapi.json` },
    ];
  },
};

export default nextConfig;
