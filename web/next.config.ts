import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// Le chiamate /api/* vanno al backend FastAPI sullo stesso dominio: il cookie di sessione
// resta httpOnly e non servono CORS.
const apiUrl = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
