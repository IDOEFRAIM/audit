import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Dossier de build distinct pour le pilote (ne touche pas au serveur de développement).
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  cacheComponents: true,
  partialPrefetching: true,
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
