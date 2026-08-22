/**
 * Tipe yang mencerminkan kontrak artefak `dataset.json`.
 *
 * Sumber kebenaran kontrak ada di `src/newsgis/schema.py`, diekspor ke
 * `schemas/dataset.schema.json`. Berkas ini adalah pantulannya di sisi TypeScript.
 * Kalau kontrak berubah, berkas ini harus menyusul.
 *
 * Lapis sajian sengaja TIDAK mengenal jenis bencana. Ia merender menurut `kind` dan
 * `evidence_type`, bukan menurut karhutla atau gempa. Itulah yang membuat vertikal
 * bencana kedua tidak memerlukan komponen baru.
 */

export type LayerKind = "point" | "line" | "polygon" | "raster_frames";
export type VectorKind = Exclude<LayerKind, "raster_frames">;
export type EvidenceType = "observation" | "model" | "derived";
export type ModelTier = "institutional_operational" | "academic_reproduction";
export type LicenseStatus = "confirmed" | "unconfirmed";

/** [barat, selatan, timur, utara] dalam EPSG:4326. */
export type BBox = [number, number, number, number];

export interface Region {
  bbox: BBox;
  adm1?: string;
  adm2?: string;
}

export interface EventPeriod {
  start: string;
  end: string;
}

export interface Article {
  slug: string;
  version: number;
  title: string;
  hazard: string;
  region: Region;
  event_period: EventPeriod;
  published_at: string;
  event_id?: string;
}

export interface LayerStyle {
  palette?: string;
  field?: string;
  unit?: string;
  classes?: number[];
  [key: string]: unknown;
}

export interface ModelInfo {
  name: string;
  institution: string;
  tier: ModelTier;
  resolution?: string;
  initialised_at?: string;
  /** Lembaga berwenang. Wajib pada tier academic_reproduction. */
  authoritative_source?: string;
}

export interface ValueScale {
  min: number;
  max: number;
  unit: string;
  encoding: "linear_alpha" | "linear_rgb" | "categorical";
}

export interface RasterFrame {
  t: string;
  file: string;
}

export interface SimplificationInfo {
  tolerance_deg: number;
  original_bytes: number;
  final_bytes: number;
}

interface LayerBase {
  id: string;
  title: string;
  evidence_type: EvidenceType;
  /** Satu atau lebih ref sumber yang menghasilkan layer ini. */
  source_refs: string[];
  /** Wajib. Apa yang layer ini ukur, dan apa yang bukan. */
  reader_note: string;
  style?: LayerStyle;
  model?: ModelInfo;
}

export interface VectorLayer extends LayerBase {
  kind: VectorKind;
  file: string;
  simplified?: SimplificationInfo;
}

export interface RasterFramesLayer extends LayerBase {
  kind: "raster_frames";
  frames: RasterFrame[];
  bounds: BBox;
  value_scale: ValueScale;
}

export type Layer = VectorLayer | RasterFramesLayer;

export function isVectorLayer(layer: Layer): layer is VectorLayer {
  return layer.kind !== "raster_frames";
}

export function isRasterLayer(layer: Layer): layer is RasterFramesLayer {
  return layer.kind === "raster_frames";
}

export interface GeneratedBy {
  notebook: string;
  commit: string;
  run_at: string;
  environment: string;
  run_url?: string;
  runtime?: string;
}

export interface SourceEntry {
  ref: string;
  name: string;
  institution: string;
  license: string;
  license_status: LicenseStatus;
  attribution: string;
  spatial_resolution: string;
  temporal_resolution: string;
  latency: string;
  retrieved_at: string;
  endpoint: string;
  record_count?: number;
  [key: string]: unknown;
}

/** Sumber KODE, dipisah dari sumber DATA karena rezim lisensinya berbeda. */
export interface CodeReference {
  ref: string;
  name: string;
  author: string;
  url: string;
  license: string;
  license_status: LicenseStatus;
  role: string;
  commit?: string;
  language?: string;
}

export interface Provenance {
  generated_by: GeneratedBy;
  sources: SourceEntry[];
  code_references?: CodeReference[];
  limitations: string[];
  freshness_threshold_hours: number;
}

export interface Dataset {
  schema_version: string;
  article: Article;
  layers: Layer[];
  provenance: Provenance;
}

/** Satu artefak beserta letaknya, hasil pemuatan saat build. */
export interface LoadedDataset {
  dataset: Dataset;
  /** Awalan URL tempat berkas layer artefak ini berada. */
  assetBase: string;
}
