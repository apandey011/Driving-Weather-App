import type { WeatherData } from "./types";

export function toF(c: number): number {
  return Math.round(c * 9 / 5 + 32);
}

export function toMph(kmh: number): number {
  return Math.round(kmh * 0.621371);
}

// Precipitation chance (%) at or above which a dry-sky icon becomes rain/snow.
export const LIKELY_PRECIP_PROBABILITY = 50;
// At or below this air temperature, likely precipitation is shown as snow.
export const SNOW_MAX_TEMP_C = 1;
// Wind speed for the windy icon; matches the backend's wind warning advisory.
export const WINDY_KMH = 50;

export const WEATHER_ICONS = {
  clear: "☀️",
  mainlyClear: "🌤️",
  partlyCloudy: "⛅",
  cloudy: "☁️",
  clearNight: "🌙",
  fog: "🌫️",
  rain: "🌧️",
  showers: "🌦️",
  freezing: "🧊",
  snow: "🌨️",
  thunderstorm: "⛈️",
  windy: "💨",
  unknown: "❔",
} as const;

// Icons that say "no precipitation"; these can be overridden by a high
// precipitation chance or strong wind.
const DRY_ICONS: ReadonlySet<string> = new Set([
  WEATHER_ICONS.clear,
  WEATHER_ICONS.mainlyClear,
  WEATHER_ICONS.partlyCloudy,
  WEATHER_ICONS.cloudy,
  WEATHER_ICONS.clearNight,
]);

// Icon for a WMO weather code, as returned by Open-Meteo. Emoji has no
// "moon behind cloud", so partly cloudy at night is shown as cloudy.
function iconForCode(code: number, isNight: boolean): string {
  switch (code) {
    case 0: return isNight ? WEATHER_ICONS.clearNight : WEATHER_ICONS.clear;
    case 1: return isNight ? WEATHER_ICONS.clearNight : WEATHER_ICONS.mainlyClear;
    case 2: return isNight ? WEATHER_ICONS.cloudy : WEATHER_ICONS.partlyCloudy;
    case 3: return WEATHER_ICONS.cloudy;
    case 45: case 48: return WEATHER_ICONS.fog;
    case 51: case 53: case 55: return WEATHER_ICONS.rain; // drizzle
    case 56: case 57: return WEATHER_ICONS.freezing; // freezing drizzle
    case 61: case 63: case 65: return WEATHER_ICONS.rain;
    case 66: case 67: return WEATHER_ICONS.freezing; // freezing rain
    case 71: case 73: case 75: case 77: return WEATHER_ICONS.snow;
    case 80: return isNight ? WEATHER_ICONS.rain : WEATHER_ICONS.showers;
    case 81: case 82: return WEATHER_ICONS.rain; // moderate/violent showers
    case 85: case 86: return WEATHER_ICONS.snow; // snow showers
    case 95: case 96: case 99: return WEATHER_ICONS.thunderstorm;
    default: return WEATHER_ICONS.unknown;
  }
}

export type IconWeather = Pick<
  WeatherData,
  "weather_code" | "precipitation_probability" | "temperature_c" | "wind_speed_kmh" | "is_day"
>;

export interface WeatherIcon {
  emoji: string;
  // Set when the icon says more than the weather code's description,
  // e.g. "Rain likely" over "Partly cloudy".
  note?: string;
}

// `weather_code` is Open-Meteo's single most-likely outcome, while
// `precipitation_probability` comes from its ensemble runs, so they can
// disagree (e.g. "partly cloudy" with a 74% chance of rain). A dry-sky code
// with likely precipitation shows rain or snow (by temperature); otherwise a
// dry sky with strong wind shows wind.
export function weatherIcon(w: IconWeather): WeatherIcon {
  const isNight = w.is_day === false;
  const icon = iconForCode(w.weather_code, isNight);
  const precipLikely = w.precipitation_probability >= LIKELY_PRECIP_PROBABILITY;

  if (icon === WEATHER_ICONS.showers && precipLikely) {
    return { emoji: WEATHER_ICONS.rain };
  }
  if (DRY_ICONS.has(icon)) {
    if (precipLikely) {
      return w.temperature_c <= SNOW_MAX_TEMP_C
        ? { emoji: WEATHER_ICONS.snow, note: "Snow likely" }
        : { emoji: WEATHER_ICONS.rain, note: "Rain likely" };
    }
    if (w.wind_speed_kmh >= WINDY_KMH) {
      return { emoji: WEATHER_ICONS.windy, note: "Windy" };
    }
  }
  return { emoji: icon };
}

export function weatherEmoji(w: IconWeather): string {
  return weatherIcon(w).emoji;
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

function utcOffsetLabel(date: Date, timeZone?: string): string | undefined {
  return new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "shortOffset" })
    .formatToParts(date)
    .find((part) => part.type === "timeZoneName")?.value;
}

/**
 * Clock time for an ISO timestamp. With a time zone (the trip's starting
 * location), the time is shown there, and the zone is named (e.g. "PST") when
 * it differs from the viewer's own.
 */
export function formatTime(iso: string, timeZone?: string | null): string {
  const date = new Date(iso);
  const base: Intl.DateTimeFormatOptions = { hour: "2-digit", minute: "2-digit" };
  if (!timeZone) return date.toLocaleTimeString([], base);
  try {
    const showZone = utcOffsetLabel(date, timeZone) !== utcOffsetLabel(date);
    return date.toLocaleTimeString([], {
      ...base,
      timeZone,
      ...(showZone ? { timeZoneName: "short" } : {}),
    });
  } catch {
    return date.toLocaleTimeString([], base); // unknown zone name
  }
}
