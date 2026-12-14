import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { forwardRef } from "react";
import LocationForm from "./LocationForm";

vi.mock("./PlaceAutocomplete", () => ({
  default: forwardRef(function MockPlaceAutocomplete(props: any, ref: any) {
    return (
      <input
        ref={ref}
        placeholder={props.placeholder}
        required={props.required}
        data-testid={props.placeholder}
      />
    );
  }),
}));

describe("LocationForm", () => {
  it("renders origin input, destination input, datetime input, and submit button", () => {
    render(<LocationForm onSubmit={vi.fn()} loading={false} />);
    expect(screen.getByTestId("Starting location")).toBeInTheDocument();
    expect(screen.getByTestId("Destination")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /get route weather/i })).toBeInTheDocument();
    // datetime-local input
    const datetimeInput = document.querySelector('input[type="datetime-local"]');
    expect(datetimeInput).toBeInTheDocument();
  });

  it("shows 'Loading...' on submit button when loading is true", () => {
    render(<LocationForm onSubmit={vi.fn()} loading={true} />);
    expect(screen.getByRole("button", { name: /loading/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /loading/i })).toBeDisabled();
  });

  it("shows validation error when both fields are empty", async () => {
    render(<LocationForm onSubmit={vi.fn()} loading={false} />);
    const form = screen.getByRole("button", { name: /get route weather/i }).closest("form");
    expect(form).toBeTruthy();

    fireEvent.submit(form!);

    await waitFor(() => {
      expect(screen.getByText("Please enter both origin and destination.")).toBeInTheDocument();
    });
  });

  it("shows validation error when origin equals destination", async () => {
    const user = userEvent.setup();
    render(<LocationForm onSubmit={vi.fn()} loading={false} />);

    const originInput = screen.getByTestId("Starting location");
    const destInput = screen.getByTestId("Destination");
    await user.type(originInput, "San Francisco");
    await user.type(destInput, "San Francisco");
    await user.click(screen.getByRole("button", { name: /get route weather/i }));

    await waitFor(() => {
      expect(screen.getByText("Origin and destination must be different.")).toBeInTheDocument();
    });
  });

  it("calls onSubmit with correct arguments on valid submission", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<LocationForm onSubmit={onSubmit} loading={false} />);

    const originInput = screen.getByTestId("Starting location");
    const destInput = screen.getByTestId("Destination");
    await user.type(originInput, "San Francisco");
    await user.type(destInput, "Los Angeles");
    await user.click(screen.getByRole("button", { name: /get route weather/i }));

    await waitFor(() => {
      expect(onSubmit).toHaveBeenCalledTimes(1);
    });
    // First arg is origin (or originQueryRef fallback), second is destination
    expect(onSubmit.mock.calls[0][0]).toBe("San Francisco");
    expect(onSubmit.mock.calls[0][1]).toBe("Los Angeles");
  });

  it("swaps origin and destination values when swap button is clicked", async () => {
    const user = userEvent.setup();
    render(<LocationForm onSubmit={vi.fn()} loading={false} />);

    const originInput = screen.getByTestId("Starting location") as HTMLInputElement;
    const destInput = screen.getByTestId("Destination") as HTMLInputElement;

    await user.type(originInput, "San Francisco");
    await user.type(destInput, "Los Angeles");

    const swapButton = screen.getByTitle("Swap origin and destination");
    await user.click(swapButton);

    expect(originInput.value).toBe("Los Angeles");
    expect(destInput.value).toBe("San Francisco");
  });

  it("shows 'Get Route Weather' when not loading", () => {
    render(<LocationForm onSubmit={vi.fn()} loading={false} />);
    expect(screen.getByRole("button", { name: /get route weather/i })).toHaveTextContent("Get Route Weather");
  });

  it("clears validation error on valid submit", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<LocationForm onSubmit={onSubmit} loading={false} />);

    // First trigger a validation error
    const form = screen.getByRole("button", { name: /get route weather/i }).closest("form");
    expect(form).toBeTruthy();
    fireEvent.submit(form!);

    await waitFor(() => {
      expect(screen.getByText("Please enter both origin and destination.")).toBeInTheDocument();
    });

    // Now fill in valid values and submit again
    const originInput = screen.getByTestId("Starting location");
    const destInput = screen.getByTestId("Destination");
    await user.type(originInput, "San Francisco");
    await user.type(destInput, "Los Angeles");
    await user.click(screen.getByRole("button", { name: /get route weather/i }));

    await waitFor(() => {
      expect(screen.queryByText("Please enter both origin and destination.")).not.toBeInTheDocument();
    });
  });

  it("leaves now by default: no departure time is sent", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<LocationForm onSubmit={onSubmit} loading={false} />);

    expect(document.querySelector('input[type="datetime-local"]')).toHaveValue("");
    await user.type(screen.getByTestId("Starting location"), "San Francisco");
    await user.type(screen.getByTestId("Destination"), "Los Angeles");
    await user.click(screen.getByRole("button", { name: /get route weather/i }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit.mock.calls[0][2]).toBeUndefined();
  });

  it("sends a chosen departure time, and 'Leave now' clears it", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<LocationForm onSubmit={onSubmit} loading={false} />);
    const datetime = document.querySelector('input[type="datetime-local"]') as HTMLInputElement;

    fireEvent.change(datetime, { target: { value: "2030-01-01T09:30" } });
    await user.type(screen.getByTestId("Starting location"), "San Francisco");
    await user.type(screen.getByTestId("Destination"), "Los Angeles");
    fireEvent.submit(datetime.closest("form")!);
    expect(onSubmit.mock.calls[0][2]).toBe("2030-01-01T09:30");

    await user.click(screen.getByRole("button", { name: "Leave now" }));
    expect(datetime).toHaveValue("");
    fireEvent.submit(datetime.closest("form")!);
    expect(onSubmit.mock.calls[1][2]).toBeUndefined();
  });

  it("accepts a past departure set by a shared link", () => {
    const ref = { current: null as null | { fillAndSubmit: (...a: string[]) => void } };
    render(<LocationForm ref={ref as never} onSubmit={vi.fn()} loading={false} />);
    act(() => ref.current!.fillAndSubmit("SF", "LA", "SF", "LA", "2020-01-01T09:00"));
    const datetime = document.querySelector('input[type="datetime-local"]') as HTMLInputElement;
    expect(datetime).toHaveValue("2020-01-01T09:00");
    expect(datetime.checkValidity()).toBe(true);
  });
});
