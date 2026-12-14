import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import PlaceAutocomplete from "./PlaceAutocomplete";

vi.mock("@vis.gl/react-google-maps", () => ({
  useMapsLibrary: () => null,
}));

function stubGeolocation(errorCode: number | null) {
  const geolocation = {
    getCurrentPosition: vi.fn((_ok: PositionCallback, fail: PositionErrorCallback) => {
      if (errorCode !== null) {
        fail({ code: errorCode, PERMISSION_DENIED: 1, POSITION_UNAVAILABLE: 2, TIMEOUT: 3, message: "" } as GeolocationPositionError);
      }
    }),
  };
  Object.defineProperty(navigator, "geolocation", { configurable: true, value: geolocation });
}

describe("PlaceAutocomplete current location", () => {
  afterEach(() => {
    delete (navigator as { geolocation?: Geolocation }).geolocation;
  });

  async function clickUseLocation() {
    const user = userEvent.setup();
    render(<PlaceAutocomplete placeholder="Starting location" onCurrentLocation={vi.fn()} />);
    await user.click(screen.getByPlaceholderText("Starting location"));
    await user.click(screen.getByRole("button", { name: /use current location/i }));
  }

  it("explains when location permission is denied", async () => {
    stubGeolocation(1);
    await clickUseLocation();
    expect(screen.getByRole("alert")).toHaveTextContent("Location access is blocked");
  });

  it("explains when the location can't be found", async () => {
    stubGeolocation(3);
    await clickUseLocation();
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't get your location");
  });

  it("clears the message when the user types", async () => {
    stubGeolocation(1);
    await clickUseLocation();
    await userEvent.setup().type(screen.getByPlaceholderText("Starting location"), "S");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
