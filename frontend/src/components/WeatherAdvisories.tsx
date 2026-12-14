import { WeatherAdvisory } from "../types";
import { toMph } from "../utils";

interface Props {
  advisories: WeatherAdvisory[];
  useFahrenheit?: boolean;
}

function windSpeed(kmh: number, useFahrenheit: boolean): string {
  return useFahrenheit ? `${toMph(kmh)} mph` : `${Math.round(kmh)} km/h`;
}

export default function WeatherAdvisories({ advisories, useFahrenheit = true }: Props) {
  if (advisories.length === 0) return null;

  return (
    <div className="advisories">
      {advisories.map((adv) => (
        <div key={`${adv.type}-${adv.severity}`} className={`advisory advisory-${adv.severity}`}>
          <span className="advisory-icon">
            {adv.severity === "danger" ? "\u26A0\uFE0F" : "\u26A0"}
          </span>
          <span className="advisory-message">
            {adv.message}
            {adv.wind_speed_kmh != null && ` (${windSpeed(adv.wind_speed_kmh, useFahrenheit)})`}
          </span>
        </div>
      ))}
    </div>
  );
}
