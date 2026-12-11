import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static export: no Node server required to view the portal, consistent with the rest
  // of this project (deterministic, offline, no API/server needed to inspect results).
  output: "export",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
