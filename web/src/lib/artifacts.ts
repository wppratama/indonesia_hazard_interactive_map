/**
 * Pemuat artefak saat build.
 *
 * Membaca `dataset.json` dari sistem berkas dan mengubahnya menjadi rute statis.
 * Tidak ada pembacaan artefak saat pembaca membuka halaman: seluruh manifes sudah
 * tertanam di HTML, dan hanya berkas geometri yang diambil peramban secara lazy.
 */

import fs from "node:fs";
import path from "node:path";

import { ARTIFACT_DIR, assetUrl } from "./config";
import type { Dataset, LoadedDataset } from "./types";

const DATASET_FILENAME = "dataset.json";

function findDatasetFiles(root: string): string[] {
  if (!fs.existsSync(root)) return [];
  const found: string[] = [];

  const walk = (dir: string) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      // Direktori staging tidak pernah menjadi artefak terbit.
      if (entry.name.startsWith(".")) continue;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(full);
      } else if (entry.name === DATASET_FILENAME) {
        found.push(full);
      }
    }
  };

  walk(root);
  return found.sort();
}

function readDataset(file: string): Dataset | null {
  try {
    return JSON.parse(fs.readFileSync(file, "utf-8")) as Dataset;
  } catch (error) {
    // Artefak rusak dilaporkan, bukan ditelan. Gerbang build di CI sudah menolaknya
    // lebih dulu, jadi kalau sampai di sini berarti ada yang melewati validator.
    console.error(`[artifacts] gagal membaca ${file}: ${String(error)}`);
    return null;
  }
}

let cache: LoadedDataset[] | null = null;

/** Muat seluruh artefak. Hasilnya di-cache karena build memanggilnya berkali-kali. */
export function loadAllDatasets(): LoadedDataset[] {
  if (cache) return cache;

  const root = path.resolve(ARTIFACT_DIR);
  const loaded: LoadedDataset[] = [];

  for (const file of findDatasetFiles(root)) {
    const dataset = readDataset(file);
    if (!dataset) continue;
    const { slug, version } = dataset.article;
    loaded.push({
      dataset,
      assetBase: assetUrl(slug, version, "").replace(/\/$/, ""),
    });
  }

  cache = loaded;
  return loaded;
}

/** Kelompokkan artefak menurut slug, terurut versi menurun. */
export function groupBySlug(): Map<string, LoadedDataset[]> {
  const grouped = new Map<string, LoadedDataset[]>();
  for (const item of loadAllDatasets()) {
    const slug = item.dataset.article.slug;
    const bucket = grouped.get(slug) ?? [];
    bucket.push(item);
    grouped.set(slug, bucket);
  }
  for (const bucket of grouped.values()) {
    bucket.sort((a, b) => b.dataset.article.version - a.dataset.article.version);
  }
  return grouped;
}

/**
 * Versi terbaru setiap artikel, terurut menurut tanggal kejadian menurun.
 *
 * Versi lama tetap dapat diakses lewat rute berversi, karena Requirement 7
 * mengharuskan arsip imutabel: artikel lama harus tetap menampilkan data
 * sebagaimana adanya saat ditulis.
 */
export function latestPerArticle(): LoadedDataset[] {
  const latest = [...groupBySlug().values()].map((bucket) => bucket[0]!);
  return latest.sort((a, b) =>
    b.dataset.article.event_period.start.localeCompare(
      a.dataset.article.event_period.start,
    ),
  );
}

export function findDataset(slug: string, version?: number): LoadedDataset | undefined {
  const bucket = groupBySlug().get(slug);
  if (!bucket) return undefined;
  if (version === undefined) return bucket[0];
  return bucket.find((item) => item.dataset.article.version === version);
}

/** Nomor versi selain yang sedang dilihat, untuk tautan riwayat koreksi. */
export function otherVersions(slug: string, current: number): number[] {
  const bucket = groupBySlug().get(slug) ?? [];
  return bucket
    .map((item) => item.dataset.article.version)
    .filter((version) => version !== current);
}

export function allHazards(): string[] {
  const hazards = new Set(
    loadAllDatasets().map((item) => item.dataset.article.hazard),
  );
  return [...hazards].sort();
}

/** Properti yang dicoba berurutan sebagai label baris pada tabel padanan teks. */
const LABEL_KEYS = ["nama", "name", "kabupaten", "wilayah", "label", "id"];

export interface LayerSummary {
  featureCount: number;
  field?: string;
  unit?: string;
  min?: number;
  max?: number;
  total?: number;
  top: Array<{ label: string; value: number }>;
}

/**
 * Ringkas satu layer vektor dengan membaca geometrinya saat build.
 *
 * Requirement 9.5 mewajibkan setiap visualisasi punya padanan teks, dan Requirement 1.6
 * mewajibkan narasi tetap terbaca bila peta gagal dirender. Ringkasan ini melayani
 * keduanya, dan karena dirender di server ia tetap ada tanpa JavaScript.
 */
export function summariseVectorLayer(
  slug: string,
  version: number,
  file: string,
  field?: string,
  unit?: string,
): LayerSummary | null {
  const filePath = path.resolve(ARTIFACT_DIR, slug, `v${version}`, file);
  if (!fs.existsSync(filePath)) return null;

  let collection: {
    features?: Array<{ properties?: Record<string, unknown> | null }>;
  };
  try {
    collection = JSON.parse(fs.readFileSync(filePath, "utf-8"));
  } catch (error) {
    console.error(`[artifacts] gagal membaca ${filePath}: ${String(error)}`);
    return null;
  }

  const features = collection.features ?? [];
  const summary: LayerSummary = { featureCount: features.length, field, unit, top: [] };
  if (!field) return summary;

  const values: Array<{ label: string; value: number }> = [];
  for (const [index, feature] of features.entries()) {
    const properties = feature.properties ?? {};
    const value = Number(properties[field]);
    if (!Number.isFinite(value)) continue;

    const labelKey = LABEL_KEYS.find(
      (key) => typeof properties[key] === "string" && properties[key],
    );
    values.push({
      label: labelKey ? String(properties[labelKey]) : `Fitur ${index + 1}`,
      value,
    });
  }

  if (values.length === 0) return summary;

  const numbers = values.map((item) => item.value);
  summary.min = Math.min(...numbers);
  summary.max = Math.max(...numbers);
  summary.total = numbers.reduce((sum, value) => sum + value, 0);
  summary.top = [...values].sort((a, b) => b.value - a.value).slice(0, 5);

  return summary;
}
