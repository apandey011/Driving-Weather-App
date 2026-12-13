export function toF(c: number): number {
  return Math.round(c * 9 / 5 + 32);
}

export function toMph(kmh: number): number {
  return Math.round(kmh * 0.621371);
}

// Probability (%) at or above which a clear/cloudy hour gets a rain icon.
export const LIKELY_RAIN_PROBABILITY = 50;

// `code` is Open-Meteo's single most-likely outcome; `precipProbability` comes
// from its ensemble runs. They can disagree (e.g. "partly cloudy" with 74% rain
// chance), so for codes 0-3 a high probability upgrades the icon to rain-likely.
export function weatherEmoji(code: number, precipProbability = 0): string {
  if (code <= 3 && precipProbability >= LIKELY_RAIN_PROBABILITY) return "\uD83C\uDF26\uFE0F";
  if (code === 0) return "\u2600\uFE0F";
  if (code <= 3) return "\u26C5";
  if (code <= 48) return "\uD83C\uDF2B\uFE0F";
  if (code <= 55) return "\uD83C\uDF26\uFE0F";
  if (code <= 67) return "\uD83C\uDF27\uFE0F";
  if (code <= 77) return "\u2744\uFE0F";
  if (code <= 82) return "\uD83C\uDF26\uFE0F";
  if (code <= 86) return "\uD83C\uDF28\uFE0F";
  return "\u26A1";
}

export function formatDuration(minutes: number): string {
  if (minutes < 60) return `${Math.round(minutes)} min`;
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
}

export function formatDurationCompact(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return `+${h}:${String(m).padStart(2, "0")}`;
}

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}
