import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // API 代理配置
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:3777'}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
