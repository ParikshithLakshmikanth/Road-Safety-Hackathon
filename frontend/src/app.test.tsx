// @vitest-environment jsdom
import { expect, test, vi } from "vitest";
import { render, fireEvent, screen } from "@testing-library/react";
import Library from "./Library";
import { newer, time, type Snap, type Case } from "./domain";
test("F07 the selected guided scenario survives a launch outage", () => {
  const start = vi.fn();
  const view = render(
    <Library
      items={[]}
      start={start}
      failure={{ scenario: "S21", message: "Unable to connect" }}
      offline
    />,
  );
  const retry = screen.getByRole("button", { name: "Retry S21" });
  expect(document.activeElement).toBe(retry);
  fireEvent.click(retry);
  expect(start).toHaveBeenCalledWith("S21");
  view.rerender(<Library items={[]} start={start} opening="S21" />);
  fireEvent.click(screen.getByRole("button", { name: "S22" }));
  expect(start).toHaveBeenCalledTimes(1);
  view.unmount();
});
test("F07 library filters and starts the selected ID", () => {
  const items = ["deck", "direction"].map(
    (ambiguity, i) =>
      ({
        id: "S0" + (i + 1),
        title: ambiguity,
        language: "en",
        ambiguity,
        district: i ? "canal" : "interchange",
        outline: [
          [
            [0, 0],
            [10, 12 + i],
          ],
        ],
        fleet: ["van"],
      }) as Case,
  );
  const start = vi.fn();
  render(<Library items={items} start={start} />);
  const filter = screen.getByLabelText("district");
  fireEvent.change(filter, { target: { value: "canal" } });
  expect(screen.queryByText("deck", { selector: "b" })).toBeNull();
  fireEvent.change(filter, { target: { value: "" } });
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "deck" },
  });
  expect(screen.queryByText("direction", { selector: "b" })).toBeNull();
  fireEvent.click(screen.getByText("deck", { selector: "b" }));
  expect(start).toHaveBeenCalledWith("S01");
});
test("F06 out-of-order updates never rewind the live incident", () => {
  const state = { id: "incident", revision: 7, v: 1 } as Snap;
  expect(newer(state, { ...state, revision: 2 })).toBe(state);
  expect(newer(state, { ...state, revision: 9 }).revision).toBe(9);
  expect(() => newer(state, { ...state, v: 2 } as unknown as Snap)).toThrow();
});
test("I06 unreachable and rounding", () => {
  expect(time(null)).toBe("Unreachable");
  expect(time(119.9)).toBe("2m 0s");
});
