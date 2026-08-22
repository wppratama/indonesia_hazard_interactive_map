/**
 * Konfigurasi lapis sajian.
 *
 * `ARTIFACT_BASE_URL` adalah satu variabel yang direncanakan sejak tugas 4.1 untuk
 * memindahkan artefak besar ke R2 nanti tanpa perubahan kode. Semua rujukan berkas
 * layer melewatinya.
 */

/** Direktori tempat dataset.json dibaca saat build. Sisi server saja. */
export const ARTIFACT_DIR = process.env.ARTIFACT_DIR ?? "../public/data";

/** Asal berkas layer bagi peramban. Ganti ke URL R2 saat artefak dipindahkan. */
export const ARTIFACT_BASE_URL = (
  process.env.PUBLIC_ARTIFACT_BASE_URL ?? "/data"
).replace(/\/$/, "");

/**
 * Gaya peta dasar.
 *
 * Bakunya memakai demotiles MapLibre, yang merupakan endpoint peragaan dan BUKAN
 * untuk produksi. Tugas 8.2 menggantinya dengan ekstrak Indonesia dari Protomaps
 * dalam format PMTiles yang disimpan sendiri di R2, supaya tidak ada kuota pihak
 * ketiga dan tidak ada biaya egress.
 */
export const BASEMAP_STYLE =
  process.env.PUBLIC_BASEMAP_STYLE ?? "https://demotiles.maplibre.org/style.json";

export const BASEMAP_IS_PROVISIONAL = BASEMAP_STYLE.includes("demotiles.maplibre.org");

/** Atribusi peta dasar. ODbL mewajibkannya begitu basemap OSM dipakai. */
export const BASEMAP_ATTRIBUTION =
  process.env.PUBLIC_BASEMAP_ATTRIBUTION ?? "© Kontributor OpenStreetMap";

export const SITE_NAME = "WebGIS Berita Indonesia";

export const SITE_TAGLINE =
  "Jurnalisme data geospasial yang menunjukkan cara kerjanya, bukan hanya hasilnya.";

/** Zona waktu tampilan. Artefak selalu menyimpan UTC. */
export const DISPLAY_TIMEZONE = "Asia/Jakarta";
export const DISPLAY_TIMEZONE_LABEL = "WIB";

export function assetUrl(slug: string, version: number, file: string): string {
  return `${ARTIFACT_BASE_URL}/${slug}/v${version}/${file}`;
}
