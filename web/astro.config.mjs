import { defineConfig } from "astro/config";

// Keluaran statis murni. Tidak ada adapter SSR, karena satu-satunya cara memenuhi
// syarat "aktif 24 jam dengan biaya nol" adalah tidak punya proses yang bisa mati.
export default defineConfig({
  site: process.env.SITE_URL ?? "https://webgis-berita.pages.dev",
  base: process.env.BASE_PATH ?? "/",
  outDir: "./dist",
  build: {
    format: "directory",
  },
  // Peta dimuat hanya di halaman artikel, jadi biarkan Astro memecah bundelnya.
  vite: {
    build: {
      chunkSizeWarningLimit: 900,
    },
  },
});
