import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

// The repository root has its own package.json (Neon config), so pin the app root.
const appRoot = dirname(fileURLToPath(import.meta.url));

/** @type {import("next").NextConfig} */
const nextConfig = {
  turbopack: { root: appRoot },
  outputFileTracingRoot: appRoot,
};

export default nextConfig;
