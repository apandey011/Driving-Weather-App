import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import RouteMap from "./RouteMap";
import { makeRoute, makeRouteData, makeWaypoint } from "../test/fixtures";

// A fake map: projection maps lat/lng straight to pixels at zoom 0, so points
// less than 40 "degrees" apart count as overlapping markers.
const { fakeMap } = vi.hoisted(() => ({
  fakeMap: {
    fitBounds: vi.fn(),
    panTo: vi.fn(),
    getZoom: () => 0,
    addListener: () => ({ remove: () => {} }),
    getProjection: () => ({
      fromLatLngToPoint: (p: { lat: number; lng: number }) => ({ x: p.lng, y: p.lat }),
    }),
  },
}));

vi.mock("@vis.gl/react-google-maps", () => ({
  Map: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  AdvancedMarker: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  InfoWindow: ({ children }: { children?: ReactNode }) => <div>{children}</div>,
  useMap: () => fakeMap,
  useAdvancedMarkerRef: () => [() => {}, null],
}));

const noop = () => {};

function renderMap(routeData = makeRouteData(), selectedRouteIndex: number | null = 0) {
  return render(
    <RouteMap
      routeData={routeData}
      selectedRouteIndex={selectedRouteIndex}
      recommendedRouteIndex={0}
      onRouteSelect={noop}
      useFahrenheit={true}
      selectedWaypointIdx={null}
      onSelectWaypoint={noop}
      onDeselectWaypoint={noop}
    />,
  );
}

describe("RouteMap", () => {
  beforeEach(() => fakeMap.fitBounds.mockClear());

  it("frames the routes for new results but keeps the view when the selection changes", () => {
    const data = makeRouteData({
      routes: [makeRoute({ route_index: 0 }), makeRoute({ route_index: 1 })],
    });
    const view = renderMap(data, 0);
    expect(fakeMap.fitBounds).toHaveBeenCalledTimes(1);

    view.rerender(
      <RouteMap
        routeData={data}
        selectedRouteIndex={1}
        recommendedRouteIndex={0}
        onRouteSelect={noop}
        useFahrenheit={true}
        selectedWaypointIdx={null}
        onSelectWaypoint={noop}
        onDeselectWaypoint={noop}
      />,
    );
    expect(fakeMap.fitBounds).toHaveBeenCalledTimes(1);

    view.rerender(
      <RouteMap
        routeData={makeRouteData()}
        selectedRouteIndex={1}
        recommendedRouteIndex={0}
        onRouteSelect={noop}
        useFahrenheit={true}
        selectedWaypointIdx={null}
        onSelectWaypoint={noop}
        onDeselectWaypoint={noop}
      />,
    );
    expect(fakeMap.fitBounds).toHaveBeenCalledTimes(2);
  });

  it("doesn't let a waypoint without weather hide a nearby marker", () => {
    const route = makeRoute({
      waypoints: [
        makeWaypoint({ location: { lat: 37.0, lng: -122.0 }, weather: null }),
        makeWaypoint({ location: { lat: 37.0001, lng: -122.0001 }, minutes_from_start: 15 }),
      ],
    });
    const { container } = renderMap(makeRouteData({ routes: [route] }));
    expect(container.querySelectorAll(".marker-content")).toHaveLength(1);
  });
});
