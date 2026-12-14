import { MultiRouteResponse } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE || "";

interface DepartureFields {
  departure_time: string | null;
  departure_local: string | null;
}

/**
 * A departure typed into the form (no time zone) is wall-clock time at the
 * starting location: sent as departure_local so the server reads it in the
 * origin's time zone, which makes shared links mean the same moment for
 * everyone. departure_time carries the browser's reading as a fallback in
 * case the server can't determine that zone. A value with an explicit offset
 * is an exact moment and is sent as departure_time only.
 */
function departureFields(departureTime?: string): DepartureFields {
  const value = departureTime?.trim();
  if (!value) return { departure_time: null, departure_local: null };

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    throw new Error("Invalid departure time format");
  }

  if (/(Z|[+-]\d{2}:\d{2})$/i.test(value)) {
    return { departure_time: value, departure_local: null };
  }
  return { departure_time: parsed.toISOString(), departure_local: value };
}

// FastAPI errors have `detail` as a string, or (for validation errors, 422)
// a list of {msg, loc, ...} objects.
function errorMessage(detail: unknown): string | null {
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : null))
      .filter((m): m is string => !!m);
    if (messages.length) return `Invalid request: ${messages.join("; ")}`;
  }
  return null;
}

export async function fetchRouteWeather(
  origin: string,
  destination: string,
  departureTime?: string
): Promise<MultiRouteResponse> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 60000);

  try {
    const response = await fetch(`${API_BASE}/api/route-weather`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        origin,
        destination,
        ...departureFields(departureTime),
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      let message = "Failed to fetch route weather";
      try {
        const error = await response.json();
        message = errorMessage(error?.detail) ?? message;
      } catch {
        // response body wasn't JSON
      }
      throw new Error(message);
    }

    return response.json();
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error("Request timed out — please try again");
    }
    throw err;
  } finally {
    clearTimeout(timeout);
  }
}
