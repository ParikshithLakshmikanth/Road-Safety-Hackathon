import type { Point, T } from "./domain";
// Visual interpolation only. Durations and traversal order come from the engine.
export function position(
  edges: T["Segment"][],
  seconds: number,
): Point | undefined {
  for (const edge of edges) {
    if (seconds >= edge.seconds) {
      seconds -= edge.seconds;
      continue;
    }
    const pts = edge.points;
    const lengths = pts
      .slice(1)
      .map(([x, y], i) =>
        Math.hypot(
          x - pts[i][0],
          (y - pts[i][1]) * Math.cos((x * Math.PI) / 180),
        ),
      );
    let remain =
      (lengths.reduce((a, b) => a + b, 0) * Math.max(0, seconds)) /
      edge.seconds;
    for (const [i, length] of lengths.entries()) {
      if (length > 0 && remain <= length)
        return pts[i].map(
          (a, j) => a + ((pts[i + 1][j] - a) * remain) / length,
        ) as Point;
      remain -= length;
    }
  }
  return edges.at(-1)?.points.at(-1);
}
