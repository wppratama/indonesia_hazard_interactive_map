/**
 * Pemformatan tampilan.
 *
 * Artefak selalu menyimpan UTC. Konversi ke WIB hanya terjadi di sini, supaya
 * perbandingan antar artefak tidak pernah ambigu.
 *
 * Catatan penting tentang kesegaran data: situs ini statis, jadi "sekarang" di sisi
 * server terbeku pada waktu build. Umur data karena itu TIDAK dihitung saat build.
 * Yang dirender adalah cap waktu absolut, dan umur relatifnya dihitung di peramban.
 * Tanpa JavaScript, pembaca tetap melihat cap waktu absolut yang selalu benar.
 */

import { DISPLAY_TIMEZONE, DISPLAY_TIMEZONE_LABEL } from "./config";

const DATE_TIME = new Intl.DateTimeFormat("id-ID", {
  timeZone: DISPLAY_TIMEZONE,
  dateStyle: "long",
  timeStyle: "short",
});

const DATE_ONLY = new Intl.DateTimeFormat("id-ID", {
  timeZone: DISPLAY_TIMEZONE,
  dateStyle: "long",
});

const DATE_SHORT = new Intl.DateTimeFormat("id-ID", {
  timeZone: DISPLAY_TIMEZONE,
  day: "numeric",
  month: "short",
  year: "numeric",
});

export function formatDateTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return `${DATE_TIME.format(parsed)} ${DISPLAY_TIMEZONE_LABEL}`;
}

export function formatDate(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return DATE_ONLY.format(parsed);
}

export function formatPeriod(start: string, end: string): string {
  if (start === end) return formatDate(start);
  const a = new Date(start);
  const b = new Date(end);
  if (Number.isNaN(a.getTime()) || Number.isNaN(b.getTime())) {
    return `${start} sampai ${end}`;
  }
  return `${DATE_SHORT.format(a)} sampai ${DATE_SHORT.format(b)}`;
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("id-ID").format(value);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Cap waktu pengambilan terbaru di antara seluruh sumber. */
export function newestRetrieval(retrievedAt: string[]): string | null {
  const valid = retrievedAt
    .map((iso) => ({ iso, time: new Date(iso).getTime() }))
    .filter((item) => !Number.isNaN(item.time));
  if (valid.length === 0) return null;
  valid.sort((a, b) => b.time - a.time);
  return valid[0]!.iso;
}

export const EVIDENCE_LABEL: Record<string, string> = {
  observation: "Observasi",
  model: "Model",
  derived: "Turunan",
};

export const EVIDENCE_EXPLANATION: Record<string, string> = {
  observation:
    "Hasil pengukuran instrumen, biasanya satelit. Yang ditampilkan adalah apa yang " +
    "terdeteksi, bukan perkiraan.",
  model:
    "Keluaran model numerik, bukan hasil pengukuran. Nilainya adalah perkiraan yang " +
    "bergantung pada asumsi dan resolusi model.",
  derived:
    "Hasil perhitungan atas data lain, misalnya penggabungan data populasi dengan " +
    "peta intensitas. Ketidakpastian sumbernya ikut terbawa.",
};

export const KIND_LABEL: Record<string, string> = {
  point: "Titik",
  line: "Garis",
  polygon: "Poligon",
  raster_frames: "Raster deret waktu",
};

export const TIER_LABEL: Record<string, string> = {
  institutional_operational: "Model operasional lembaga resmi",
  academic_reproduction: "Reproduksi metode akademik",
};
