// @vitest-environment jsdom
import { expect, test, vi } from "vitest";
import { render, fireEvent, screen } from "@testing-library/react";
import Library from "./Library";
import Inspector from "./Inspector";
import {
  newer,
  riskSummary,
  shouldPauseAutoplay,
  time,
  type Snap,
  type Case,
  type T,
} from "./domain";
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
test("OQ-BUG-004 riskSummary distinguishes unreachable recovery from +0s", () => {
  const reachable = {
    unit: "MED-01",
    site: "A",
    seconds: 80,
    meters: 960,
    edges: [],
    outcomes: {
      A: { seconds: 80, meters: 960, recovery: [], via: "direct" },
      B: { seconds: 203, meters: 2200, recovery: [], via: "backup" },
    },
  } as T["Action"];
  expect(riskSummary(reachable)).toBe("Wrong approach · up to +2m 3s");
  const unreachable = {
    ...reachable,
    outcomes: {
      A: { seconds: 80, meters: 960, recovery: [], via: "direct" },
      B: { seconds: null, meters: null, recovery: [], via: "unreachable" },
    },
  } as T["Action"];
  expect(riskSummary(unreachable)).toBe("Wrong approach · unreachable recovery");
});
test("OQ-BUG-012 override disables infeasible action and pauses autoplay on stale/terminal states", () => {
  const send = vi.fn(async () => {});
  const snap = {
    id: "inc-1",
    v: 1,
    scenario: "S29",
    revision: 0,
    updated: "2026-12-26T00:00:00Z",
    phase: "review",
    elapsed: 0,
    progress: 0,
    language: "en",
    observations: [],
    unit: null,
    mode: "base",
    stale: false,
    changes: [],
    message: "Review",
    depth: 1,
    selected: null,
    result: null,
    graph: "abc",
    model: "bayes-1",
    disputed: false,
    withdrawn: [],
    blocked: [],
    scope: "test-scope-123456",
    scriptIndex: 0,
    scene: {
      gps: [20.3, 85.8],
      radius: 65,
      units: [],
      candidates: [
        {
          id: "A",
          point: [20.3, 85.8],
          name: "Paved",
          distance: 10,
          level: 0,
          direction: "east",
          evidence: [],
          quality: 1,
          access: ["van", "4x4"],
          edge: "roadA",
        },
      ],
      actions: [
        {
          unit: "MED-01",
          site: "A",
          seconds: 50,
          meters: 600,
          edges: [],
          outcomes: {
            A: { seconds: 50, meters: 600, recovery: [], via: "direct" },
          },
        },
      ],
      landmarks: [],
      roads: [],
      notes: [],
    },
    decision: {
      p: [1],
      best: null,
      loss: null,
      losses: [null],
      ask: null,
      reason: "Review",
      escalate: false,
      questions: [],
      window: {
        unit: null,
        edges: [],
        usable: 0,
        seconds: 0,
        allowed: false,
        reason: "None",
      },
      entropy: 0,
    },
  } as unknown as Snap;
  const view = render(
    <Inspector
      s={snap}
      tab="Engine"
      send={send}
      pick={0}
      setPick={() => {}}
      target="A"
      setTarget={() => {}}
      pack={{}}
    />,
  );
  fireEvent.change(screen.getByPlaceholderText("Record a reason"), {
    target: { value: "Try infeasible" },
  });
  const btn = screen.getByRole("button", { name: "Override and commit" });
  expect(btn.hasAttribute("disabled")).toBe(true);
  expect(screen.getByRole("status").textContent).toContain("cannot legally cover");
  view.unmount();

  expect(shouldPauseAutoplay({ ...snap, phase: "moving", stale: false })).toBe(false);
  expect(shouldPauseAutoplay({ ...snap, phase: "moving", stale: true })).toBe(true);
  for (const phase of [
    "hold",
    "discovered",
    "complete",
    "escalated",
  ] as const) {
    expect(shouldPauseAutoplay({ ...snap, phase, stale: false })).toBe(true);
  }
});
