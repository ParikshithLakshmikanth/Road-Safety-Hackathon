// @vitest-environment jsdom
import { expect, test, vi } from "vitest";
import { render, fireEvent, screen } from "@testing-library/react";
import Library from "./Library";
import { newer, time, type Snap, type Case } from "./domain";
test("F07 library filters and starts the selected ID", () => {
  const items = ["deck", "direction"].map(
    (ambiguity, i) =>
      ({
        id: "S0" + (i + 1),
        title: ambiguity,
        language: "en",
        ambiguity,
        fleet: ["van"],
      }) as Case,
  );
  const start = vi.fn();
  render(<Library items={items} start={start} />);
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
