import {
  toF, toMph, weatherEmoji, weatherIcon, LIKELY_PRECIP_PROBABILITY, SNOW_MAX_TEMP_C, WINDY_KMH,
  formatDuration, formatDurationCompact, formatTime,
} from "./utils";
import type { IconWeather } from "./utils";

describe("toF", () => {
  it("converts 0°C to 32°F", () => {
    expect(toF(0)).toBe(32);
  });

  it("converts 100°C to 212°F", () => {
    expect(toF(100)).toBe(212);
  });

  it("converts -40°C to -40°F", () => {
    expect(toF(-40)).toBe(-40);
  });

  it("rounds 20.5°C to 69°F", () => {
    expect(toF(20.5)).toBe(69);
  });
});

describe("toMph", () => {
  it("converts 0 km/h to 0 mph", () => {
    expect(toMph(0)).toBe(0);
  });

  it("converts 100 km/h to 62 mph", () => {
    expect(toMph(100)).toBe(62);
  });

  it("converts 1.609 km/h to 1 mph", () => {
    expect(toMph(1.609)).toBe(1);
  });
});

describe("weatherIcon", () => {
  // Built from code points so the expected values don't depend on how emoji
  // are typed in the source file.
  const cp = (...points: number[]) => String.fromCodePoint(...points);
  const SUN = cp(0x2600, 0xfe0f);
  const MAINLY_CLEAR = cp(0x1f324, 0xfe0f);
  const PARTLY_CLOUDY = cp(0x26c5);
  const CLOUD = cp(0x2601, 0xfe0f);
  const MOON = cp(0x1f319);
  const FOG = cp(0x1f32b, 0xfe0f);
  const RAIN = cp(0x1f327, 0xfe0f);
  const SHOWERS = cp(0x1f326, 0xfe0f);
  const ICE = cp(0x1f9ca);
  const SNOW = cp(0x1f328, 0xfe0f);
  const THUNDER = cp(0x26c8, 0xfe0f);
  const WIND = cp(0x1f4a8);
  const UNKNOWN = cp(0x2754);

  // A mild, calm, mostly-dry daytime hour; each test overrides what it needs.
  const w = (code: number, over: Partial<IconWeather> = {}): IconWeather => ({
    weather_code: code,
    precipitation_probability: 10,
    temperature_c: 15,
    wind_speed_kmh: 10,
    is_day: true,
    ...over,
  });

  describe("by weather code, daytime", () => {
    it.each([
      [0, "clear sky", SUN],
      [1, "mainly clear", MAINLY_CLEAR],
      [2, "partly cloudy", PARTLY_CLOUDY],
      [3, "overcast", CLOUD],
      [45, "fog", FOG],
      [48, "rime fog", FOG],
      [51, "light drizzle", RAIN],
      [53, "moderate drizzle", RAIN],
      [55, "dense drizzle", RAIN],
      [56, "light freezing drizzle", ICE],
      [57, "dense freezing drizzle", ICE],
      [61, "slight rain", RAIN],
      [63, "moderate rain", RAIN],
      [65, "heavy rain", RAIN],
      [66, "light freezing rain", ICE],
      [67, "heavy freezing rain", ICE],
      [71, "slight snow", SNOW],
      [73, "moderate snow", SNOW],
      [75, "heavy snow", SNOW],
      [77, "snow grains", SNOW],
      [80, "slight rain showers", SHOWERS],
      [81, "moderate rain showers", RAIN],
      [82, "violent rain showers", RAIN],
      [85, "slight snow showers", SNOW],
      [86, "heavy snow showers", SNOW],
      [95, "thunderstorm", THUNDER],
      [96, "thunderstorm with slight hail", THUNDER],
      [99, "thunderstorm with heavy hail", THUNDER],
      [999, "unknown code", UNKNOWN],
    ])("code %i (%s) -> %s", (code, _desc, icon) => {
      expect(weatherEmoji(w(code))).toBe(icon);
    });
  });

  describe("at night", () => {
    it.each([
      [0, MOON],
      [1, MOON],
      [2, CLOUD],
      [3, CLOUD],
      [45, FOG],
      [61, RAIN],
      [71, SNOW],
      [80, RAIN],
      [95, THUNDER],
    ])("code %i -> %s (no sun)", (code, icon) => {
      expect(weatherEmoji(w(code, { is_day: false }))).toBe(icon);
    });

    it("treats a missing or null is_day as daytime", () => {
      expect(weatherEmoji(w(0, { is_day: undefined }))).toBe(SUN);
      expect(weatherEmoji(w(0, { is_day: null }))).toBe(SUN);
    });
  });

  describe("likely precipitation", () => {
    it.each([0, 1, 2, 3])("dry-sky code %i with a 74%% chance shows rain", (code) => {
      expect(weatherIcon(w(code, { precipitation_probability: 74 }))).toEqual({
        emoji: RAIN,
        note: "Rain likely",
      });
    });

    it("applies at night too", () => {
      expect(weatherEmoji(w(0, { is_day: false, precipitation_probability: 74 }))).toBe(RAIN);
    });

    it("drops the sun from slight showers", () => {
      expect(weatherIcon(w(80, { precipitation_probability: 74 }))).toEqual({ emoji: RAIN });
    });

    it("switches at exactly the threshold", () => {
      expect(weatherEmoji(w(2, { precipitation_probability: LIKELY_PRECIP_PROBABILITY }))).toBe(RAIN);
      expect(weatherEmoji(w(2, { precipitation_probability: LIKELY_PRECIP_PROBABILITY - 1 }))).toBe(
        PARTLY_CLOUDY,
      );
    });

    it("shows snow at or below the snow temperature", () => {
      expect(
        weatherIcon(w(2, { precipitation_probability: 80, temperature_c: SNOW_MAX_TEMP_C })),
      ).toEqual({ emoji: SNOW, note: "Snow likely" });
      expect(weatherEmoji(w(3, { precipitation_probability: 80, temperature_c: -6 }))).toBe(SNOW);
      expect(
        weatherEmoji(w(3, { precipitation_probability: 80, temperature_c: SNOW_MAX_TEMP_C + 0.1 })),
      ).toBe(RAIN);
    });

    it("never overrides codes that already describe the weather", () => {
      const harsh = { precipitation_probability: 95, temperature_c: -5, wind_speed_kmh: 90 };
      expect(weatherEmoji(w(45, harsh))).toBe(FOG);
      expect(weatherEmoji(w(51, harsh))).toBe(RAIN);
      expect(weatherEmoji(w(66, harsh))).toBe(ICE);
      expect(weatherEmoji(w(75, harsh))).toBe(SNOW);
      expect(weatherEmoji(w(95, harsh))).toBe(THUNDER);
      expect(weatherEmoji(w(999, harsh))).toBe(UNKNOWN);
    });
  });

  describe("wind", () => {
    it("shows wind for a dry sky at the windy threshold", () => {
      expect(weatherIcon(w(2, { wind_speed_kmh: WINDY_KMH }))).toEqual({ emoji: WIND, note: "Windy" });
      expect(weatherEmoji(w(0, { is_day: false, wind_speed_kmh: 60 }))).toBe(WIND);
    });

    it("keeps the sky icon just below the threshold", () => {
      expect(weatherEmoji(w(2, { wind_speed_kmh: WINDY_KMH - 1 }))).toBe(PARTLY_CLOUDY);
    });

    it("gives likely precipitation priority over wind", () => {
      expect(weatherEmoji(w(2, { wind_speed_kmh: 70, precipitation_probability: 74 }))).toBe(RAIN);
    });
  });

  it("has no note when the icon matches the weather code", () => {
    expect(weatherIcon(w(2)).note).toBeUndefined();
    expect(weatherIcon(w(61, { precipitation_probability: 90 })).note).toBeUndefined();
  });
});

describe("formatDuration", () => {
  it("formats 0 minutes as '0 min'", () => {
    expect(formatDuration(0)).toBe("0 min");
  });

  it("formats 45 minutes as '45 min'", () => {
    expect(formatDuration(45)).toBe("45 min");
  });

  it("formats 60 minutes as '1h'", () => {
    expect(formatDuration(60)).toBe("1h");
  });

  it("formats 90 minutes as '1h 30m'", () => {
    expect(formatDuration(90)).toBe("1h 30m");
  });

  it("formats 120 minutes as '2h'", () => {
    expect(formatDuration(120)).toBe("2h");
  });
});

describe("formatDurationCompact", () => {
  it("formats 0 as '+0:00'", () => {
    expect(formatDurationCompact(0)).toBe("+0:00");
  });

  it("formats 15 as '+0:15'", () => {
    expect(formatDurationCompact(15)).toBe("+0:15");
  });

  it("formats 90 as '+1:30'", () => {
    expect(formatDurationCompact(90)).toBe("+1:30");
  });
});

describe("formatTime", () => {
  it("returns a localized time string for a valid ISO string", () => {
    const result = formatTime("2026-02-16T10:00:00Z");
    expect(typeof result).toBe("string");
    expect(result.length).toBeGreaterThan(0);
  });

describe("formatTime with a time zone", () => {
  const iso = "2026-02-16T18:00:00Z";

  it("shows the time in the given zone", () => {
    expect(formatTime(iso, "America/Los_Angeles")).toMatch(/10:00/);
  });

  it("adds the zone name when it differs from the viewer's", () => {
    // Tokyo (UTC+9, no DST) differs from any US/UTC test environment.
    expect(formatTime(iso, "Asia/Tokyo")).toMatch(/03:00.*(GMT\+9|JST)/);
  });

  it("matches the plain format in the viewer's own zone", () => {
    const own = Intl.DateTimeFormat().resolvedOptions().timeZone;
    expect(formatTime(iso, own)).toBe(formatTime(iso));
  });

  it("falls back to the viewer's zone for an unknown zone name", () => {
    expect(formatTime(iso, "Not/AZone")).toBe(formatTime(iso));
  });
});
});
