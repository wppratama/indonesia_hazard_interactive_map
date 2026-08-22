/**
 * Palet warna.
 *
 * Semua palet di sini perseptual seragam dan aman untuk defisiensi penglihatan warna,
 * sesuai Requirement 9.3. Yang sengaja dihindari adalah palet merah-hijau, karena
 * itu justru pasangan yang paling sering tidak terbedakan.
 *
 * Requirement 9.3 juga melarang warna menjadi satu-satunya pembawa makna. Karena itu
 * setiap layer selalu memakai penanda kedua: ukuran untuk titik, ketebalan dan pola
 * garis untuk garis, serta label tekstual pada legenda.
 */

export type Palette = readonly string[];

export const PALETTES: Record<string, Palette> = {
  viridis: ["#440154", "#414487", "#2a788e", "#22a884", "#7ad151", "#fde725"],
  inferno: ["#000004", "#420a68", "#932667", "#dd513a", "#fca50a", "#fcffa4"],
  magma: ["#000004", "#3b0f70", "#8c2981", "#de4968", "#fe9f6d", "#fcfdbf"],
  cividis: ["#00224e", "#123570", "#3b496c", "#575d6d", "#707173", "#a99e77"],
};

export const DEFAULT_PALETTE = "viridis";

export function palette(name?: string): Palette {
  return PALETTES[name ?? DEFAULT_PALETTE] ?? PALETTES[DEFAULT_PALETTE]!;
}

/**
 * Bangun ekspresi interpolasi MapLibre dari palet dan rentang nilai.
 *
 * Dikembalikan sebagai `unknown` karena tipe ekspresi MapLibre terlalu ketat untuk
 * dirakit dinamis, sementara bentuknya sudah dijamin benar di sini.
 */
export function colorRamp(
  field: string,
  min: number,
  max: number,
  paletteName?: string,
): unknown {
  const colors = palette(paletteName);
  const span = max - min || 1;
  const stops: unknown[] = [];
  colors.forEach((color, index) => {
    stops.push(min + (span * index) / (colors.length - 1), color);
  });
  return ["interpolate", ["linear"], ["to-number", ["get", field], min], ...stops];
}

/** Radius titik ikut membawa nilai, supaya warna bukan satu-satunya penanda. */
export function radiusRamp(field: string, min: number, max: number): unknown {
  return [
    "interpolate",
    ["linear"],
    ["to-number", ["get", field], min],
    min,
    3.5,
    max,
    11,
  ];
}

/** Ambil rentang nilai sebuah properti dari koleksi fitur. */
export function valueRange(
  features: Array<{ properties?: Record<string, unknown> | null }>,
  field: string,
): { min: number; max: number } {
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const feature of features) {
    const raw = feature.properties?.[field];
    const value = typeof raw === "number" ? raw : Number(raw);
    if (Number.isFinite(value)) {
      if (value < min) min = value;
      if (value > max) max = value;
    }
  }
  if (!Number.isFinite(min) || !Number.isFinite(max)) return { min: 0, max: 1 };
  if (min === max) return { min, max: min + 1 };
  return { min, max };
}
