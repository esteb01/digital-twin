import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: 'export',
  // /evals/ must export as evals/index.html: the S3 website origin serves folder index pages, not .html suffixes.
  trailingSlash: true,
  images: {
    unoptimized: true
  },
  transpilePackages: ['three'],
};

export default nextConfig;