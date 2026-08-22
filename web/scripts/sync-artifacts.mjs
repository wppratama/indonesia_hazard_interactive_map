/**
 * Salin artefak terbit ke direktori publik Astro.
 *
 * Dijalankan sebelum `astro dev` dan `astro build`. Dua alasan langkah ini terpisah
 * dari Astro:
 *
 * 1. Artefak dihasilkan lapis analisis (Python, atau R), bukan oleh situs. Situs hanya
 *    mengonsumsinya. Memisahkan penyalinan menjaga batas itu tetap jelas.
 * 2. Ketika artefak besar nanti pindah ke R2, langkah ini dilewati sepenuhnya dengan
 *    menyetel PUBLIC_ARTIFACT_BASE_URL ke URL eksternal. Tidak ada kode lain yang
 *    perlu berubah.
 *
 * Variabel lingkungan:
 *   ARTIFACT_DIR              direktori sumber artefak (baku: ../public/data)
 *   PUBLIC_ARTIFACT_BASE_URL  asal berkas layer bagi peramban (baku: /data)
 */

import fs from "node:fs";
import path from "node:path";

const SOURCE_DIR = path.resolve(process.env.ARTIFACT_DIR ?? "../public/data");
const TARGET_DIR = path.resolve("public/data");
const BASE_URL = process.env.PUBLIC_ARTIFACT_BASE_URL ?? "/data";

// Cloudflare Pages membatasi 20.000 berkas per situs pada paket gratis. Ambang
// peringatan dipasang jauh di bawahnya supaya ada waktu memindahkan frame raster
// ke R2 sebelum build benar-benar gagal.
const FILE_LIMIT = 20000;
const WARN_AT = 15000;

function isExternal(url) {
  return /^https?:\/\//i.test(url);
}

function countFiles(dir) {
  if (!fs.existsSync(dir)) return 0;
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    total += entry.isDirectory() ? countFiles(full) : 1;
  }
  return total;
}

function main() {
  if (isExternal(BASE_URL)) {
    console.log(`[sync] PUBLIC_ARTIFACT_BASE_URL eksternal (${BASE_URL}).`);
    console.log("[sync] Penyalinan dilewati. Artefak disajikan dari penyimpanan objek.");
    return;
  }

  if (!fs.existsSync(SOURCE_DIR)) {
    console.warn(`[sync] Direktori artefak tidak ada: ${SOURCE_DIR}`);
    console.warn("[sync] Situs akan dibangun tanpa artikel. Jalankan notebook lebih dulu.");
    fs.mkdirSync(TARGET_DIR, { recursive: true });
    return;
  }

  fs.rmSync(TARGET_DIR, { recursive: true, force: true });
  fs.mkdirSync(path.dirname(TARGET_DIR), { recursive: true });
  fs.cpSync(SOURCE_DIR, TARGET_DIR, { recursive: true });

  const total = countFiles(TARGET_DIR);
  console.log(`[sync] ${SOURCE_DIR} -> ${TARGET_DIR}`);
  console.log(`[sync] ${total} berkas artefak disalin.`);

  if (total > FILE_LIMIT) {
    console.error(
      `[sync] GAGAL: ${total} berkas melewati batas ${FILE_LIMIT} berkas per situs ` +
        "pada Cloudflare Pages paket gratis.",
    );
    console.error(
      "[sync] Pindahkan frame raster ke R2 dan setel PUBLIC_ARTIFACT_BASE_URL.",
    );
    process.exit(1);
  }

  if (total > WARN_AT) {
    console.warn(
      `[sync] PERINGATAN: ${total} berkas mendekati batas ${FILE_LIMIT}. ` +
        "Siapkan pemindahan frame raster ke R2.",
    );
  }
}

main();
