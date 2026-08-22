/**
 * Baca profil bencana saat build.
 *
 * Label dan lembaga berwenang dibaca dari `hazard_profiles.yml`, bukan di-hardcode
 * di sini. Kalau di-hardcode, menambahkan jenis bencana baru akan menuntut perubahan
 * kode lapis sajian, dan itu tepat yang dilarang Requirement 10.1.
 */

import fs from "node:fs";
import path from "node:path";

import { parse } from "yaml";

const PROFILES_PATH = path.resolve(
  process.env.HAZARD_PROFILES ?? "../hazard_profiles.yml",
);

export interface HazardProfile {
  key: string;
  label: string;
  trigger: "scheduled" | "event_triggered";
  freshnessThresholdHours: number;
  authoritativeSource: string;
}

let cache: Map<string, HazardProfile> | null = null;

export function hazardProfiles(): Map<string, HazardProfile> {
  if (cache) return cache;

  const profiles = new Map<string, HazardProfile>();

  if (!fs.existsSync(PROFILES_PATH)) {
    console.warn(`[hazards] hazard_profiles.yml tidak ditemukan di ${PROFILES_PATH}`);
    cache = profiles;
    return profiles;
  }

  const raw = parse(fs.readFileSync(PROFILES_PATH, "utf-8")) as {
    hazards?: Record<string, Record<string, unknown>>;
  };

  for (const [key, payload] of Object.entries(raw.hazards ?? {})) {
    profiles.set(key, {
      key,
      label: String(payload.label ?? key),
      trigger: (payload.trigger as HazardProfile["trigger"]) ?? "scheduled",
      freshnessThresholdHours: Number(payload.freshness_threshold_hours ?? 24),
      authoritativeSource: String(payload.authoritative_source ?? ""),
    });
  }

  cache = profiles;
  return profiles;
}

/** Label yang dapat dibaca manusia. Jatuh kembali ke kunci bila profil tak ada. */
export function hazardLabel(hazard: string): string {
  return hazardProfiles().get(hazard)?.label ?? hazard;
}

export function authoritativeSource(hazard: string): string {
  return hazardProfiles().get(hazard)?.authoritativeSource ?? "";
}
