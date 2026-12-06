import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig } from "vite";

const projectRoot = dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  root: "frontend",
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
  },
  css: {
    preprocessorOptions: {
      scss: {
        // Bootstrap 5.3 still uses Sass APIs that Dart Sass has deprecated.
        silenceDeprecations: ["color-functions", "global-builtin", "import"],
      },
    },
  },
  build: {
    emptyOutDir: true,
    manifest: true,
    outDir: resolve(projectRoot, "app/static/dist"),
    rollupOptions: {
      input: resolve(projectRoot, "frontend/src/main.js"),
    },
  },
});
