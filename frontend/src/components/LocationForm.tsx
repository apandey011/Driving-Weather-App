import { FormEvent, forwardRef, useImperativeHandle, useMemo, useRef, useState } from "react";
import PlaceAutocomplete from "./PlaceAutocomplete";
import { RecentRoute } from "./RecentRoutes";

function getLocalDateTimeString(date: Date = new Date()): string {
  const d = new Date(date);
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

function getStartOfTodayString(): string {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return getLocalDateTimeString(today);
}

function getMaxDateTimeString(): string {
  const max = new Date();
  max.setDate(max.getDate() + 10);
  return getLocalDateTimeString(max);
}

// datetime-local strings (YYYY-MM-DDTHH:mm) compare correctly as text.
function earlierOf(a: string, b: string): string {
  return b && b < a ? b : a;
}

function laterOf(a: string, b: string): string {
  return b && b > a ? b : a;
}

export interface LocationFormHandle {
  fillAndSubmit: (
    origin: string,
    destination: string,
    originDisplay: string,
    destinationDisplay: string,
    departureTime?: string
  ) => void;
}

interface Props {
  onSubmit: (
    origin: string,
    destination: string,
    departureTime?: string,
    originDisplay?: string,
    destinationDisplay?: string
  ) => void;
  loading: boolean;
  recentHistory?: RecentRoute[];
}

export default forwardRef<LocationFormHandle, Props>(
  function LocationForm({ onSubmit, loading, recentHistory }, ref) {
  const originRef = useRef<HTMLInputElement>(null);
  const destinationRef = useRef<HTMLInputElement>(null);
  const originQueryRef = useRef<string>("");
  const destinationQueryRef = useRef<string>("");
  // Wall-clock time at the starting location; "" means leave now (resolved
  // by the server when the request is made, so it never goes stale).
  const [departureTime, setDepartureTime] = useState("");
  const [validationError, setValidationError] = useState<string | null>(null);

  const recentOrigins = useMemo(() => {
    if (!recentHistory?.length) return [];
    const seen = new Set<string>();
    return recentHistory.reduce<{ display: string; query: string }[]>((acc, r) => {
      if (!seen.has(r.originDisplay)) {
        seen.add(r.originDisplay);
        acc.push({ display: r.originDisplay, query: r.origin });
      }
      return acc;
    }, []);
  }, [recentHistory]);

  const recentDestinations = useMemo(() => {
    if (!recentHistory?.length) return [];
    const seen = new Set<string>();
    return recentHistory.reduce<{ display: string; query: string }[]>((acc, r) => {
      if (!seen.has(r.destinationDisplay)) {
        seen.add(r.destinationDisplay);
        acc.push({ display: r.destinationDisplay, query: r.destination });
      }
      return acc;
    }, []);
  }, [recentHistory]);

  useImperativeHandle(ref, () => ({
    fillAndSubmit(origin, destination, originDisplay, destinationDisplay, dept) {
      if (originRef.current) originRef.current.value = originDisplay;
      if (destinationRef.current) destinationRef.current.value = destinationDisplay;
      originQueryRef.current = origin;
      destinationQueryRef.current = destination;
      if (dept) setDepartureTime(dept);
      onSubmit(origin, destination, dept, originDisplay, destinationDisplay);
    },
  }));

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const originText = originRef.current?.value.trim() || "";
    const destText = destinationRef.current?.value.trim() || "";
    if (!originText || !destText) {
      setValidationError("Please enter both origin and destination.");
      return;
    }
    if (originText === destText) {
      setValidationError("Origin and destination must be different.");
      return;
    }
    setValidationError(null);
    onSubmit(
      originQueryRef.current || originText,
      destinationQueryRef.current || destText,
      departureTime || undefined,
      originText,
      destText
    );
  }

  return (
    <form className="location-form" onSubmit={handleSubmit}>
      <div className="form-fields">
        <PlaceAutocomplete
          ref={originRef}
          placeholder="Starting location"
          onPlaceSelect={(q) => { originQueryRef.current = q; setValidationError(null); }}
          onManualEdit={() => { originQueryRef.current = ""; setValidationError(null); }}
          onCurrentLocation={(lat, lng) => { originQueryRef.current = `${lat},${lng}`; setValidationError(null); }}
          recentLocations={recentOrigins}
          required
        />
        <button
          type="button"
          className="swap-button"
          title="Swap origin and destination"
          onClick={() => {
            const tmpVal = originRef.current?.value ?? "";
            if (originRef.current) originRef.current.value = destinationRef.current?.value ?? "";
            if (destinationRef.current) destinationRef.current.value = tmpVal;
            const tmpQuery = originQueryRef.current;
            originQueryRef.current = destinationQueryRef.current;
            destinationQueryRef.current = tmpQuery;
            setValidationError(null);
          }}
        >
          ⇄
        </button>
        <PlaceAutocomplete
          ref={destinationRef}
          placeholder="Destination"
          onPlaceSelect={(q) => { destinationQueryRef.current = q; setValidationError(null); }}
          onManualEdit={() => { destinationQueryRef.current = ""; setValidationError(null); }}
          onCurrentLocation={(lat, lng) => { destinationQueryRef.current = `${lat},${lng}`; setValidationError(null); }}
          recentLocations={recentDestinations}
          required
        />
        <div className={`departure-field${departureTime ? "" : " departure-field-now"}`}>
          <input
            type="datetime-local"
            value={departureTime}
            // Widen the picker's range to include a time set by a shared link,
            // so a link with a past (or far-off) time doesn't block searching.
            min={earlierOf(getStartOfTodayString(), departureTime)}
            max={laterOf(getMaxDateTimeString(), departureTime)}
            onChange={(e) => setDepartureTime(e.target.value)}
            aria-label="Departure time at the starting location (empty to leave now)"
            title="Departure time at the starting location. Leave empty to leave now."
          />
          {departureTime ? (
            <button
              type="button"
              className="departure-now-button"
              onClick={() => setDepartureTime("")}
            >
              Leave now
            </button>
          ) : (
            <span className="departure-now-label" aria-hidden="true">Leave now</span>
          )}
        </div>
      </div>
      <button type="submit" disabled={loading}>
        {loading ? "Loading..." : "Get Route Weather"}
      </button>
      {validationError && (
        <div className="validation-error">{validationError}</div>
      )}
    </form>
  );
});
