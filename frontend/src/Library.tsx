import { useEffect, useRef, useState } from "react";
import { Search, ChevronRight, Play } from "lucide-react";
import { type Case, labels } from "./domain";
import Corridor from "./Corridor";
const playlist = ["S01", "S02", "S06", "S21", "S22", "S45", "S50"];
const filters = [
  "environment",
  "district",
  "difficulty",
  "ambiguity",
  "language",
  "source",
  "fleet",
] as const;

function Preview({ outline }: Pick<Case, "outline">) {
  if (!outline?.length) return null;
  const points = outline.flat(),
    xs = points.map((p) => p[0]),
    ys = points.map((p) => p[1]);
  const x = Math.min(0, ...xs),
    y = Math.min(0, ...ys);
  const width = Math.max(0, ...xs) - x,
    height = Math.max(0, ...ys) - y;
  const unit = Math.max(width / 74, height / 52, 1);
  const viewBox = [
    x - unit * 7,
    y - unit * 7,
    width + unit * 14,
    height + unit * 14,
  ].join(" ");
  return (
    <svg className="roadPreview" viewBox={viewBox} aria-hidden="true">
      {outline.map((line, i) => (
        <polyline
          key={i}
          points={line.map((p) => p.join(",")).join(" ")}
          fill="none"
          stroke="#91b5ca"
          strokeWidth="1.5"
          vectorEffect="non-scaling-stroke"
        />
      ))}
      <circle
        r={unit * 4}
        fill="#40efcd"
        stroke="#132a39"
        strokeWidth={unit * 1.6}
      />
    </svg>
  );
}
export default function Library({
  items,
  start,
  opening,
  failure,
  offline,
}: {
  items: Case[];
  start: (id: string) => void;
  opening?: string;
  failure?: { scenario: string; message: string };
  offline?: boolean;
}) {
  const [q, setQ] = useState(""),
    [extra, setExtra] = useState<Record<string, string>>({});
  const retry = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (failure) retry.current?.focus();
  }, [failure]);
  const hits = items.filter(
    ({ outline, ...x }) =>
      Object.values(x).join(" ").toLowerCase().includes(q.toLowerCase()) &&
      filters.every((k) => !extra[k] || [x[k]].flat().includes(extra[k])),
  );
  return (
    <section className="library">
      <h1>Scenario library</h1>
      <p>
        Explore {items.length} synthetic incidents. Opening a scenario starts a
        fresh simulation.
      </p>
      {opening ? (
        <div className="launchNotice" role="status">
          Opening {opening}…
        </div>
      ) : failure || offline ? (
        <div className="launchNotice" role="alert">
          <div>
            <strong>
              {failure
                ? `Couldn’t open ${failure.scenario}`
                : "Simulation disconnected"}
            </strong>
            <p>
              {failure?.message ??
                "The current simulation is paused. Reconnecting to the server…"}
            </p>
            {offline && (
              <p>
                Start the server from the OneQuestion folder with{" "}
                <code>python run.py start</code> or keep{" "}
                <code>python run.py</code> open. Then choose a scenario.
              </p>
            )}
          </div>
          {failure && (
            <button ref={retry} onClick={() => start(failure.scenario)}>
              Retry {failure.scenario}
            </button>
          )}
        </div>
      ) : null}
      <div className="bar" role="group" aria-label="Guided demo">
        <strong>Guided demo</strong>
        {playlist.map((id) => (
          <button key={id} disabled={!!opening} onClick={() => start(id)}>
            <Play size={13} />
            {id}
          </button>
        ))}
      </div>
      <Corridor />
      <div className="bar">
        <Search size={17} />
        <input
          type="search"
          placeholder="Search scenarios"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        {filters.map((k) => (
          <select
            key={k}
            aria-label={k}
            value={extra[k] || ""}
            onChange={(e) => setExtra({ ...extra, [k]: e.target.value })}
          >
            <option value="">All {k}</option>
            {[...new Set(items.flatMap((x) => x[k]).filter(Boolean))]
              .sort()
              .map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
          </select>
        ))}
      </div>
      {!hits.length && <p>No matching incidents. Try fewer filters.</p>}
      <div className="casegrid">
        {hits.map((x) => (
          <button
            key={x.id}
            data-case={x.id}
            disabled={!!opening}
            onClick={() => start(x.id)}
          >
            <Preview outline={x.outline} />
            <div>
              <span className="code">{x.id}</span>
              <b>{x.title}</b>
              <aside>
                {x.district} · {x.environment} · {x.ambiguity} · {x.difficulty}{" "}
                · {labels[x.language as keyof typeof labels]}
              </aside>
            </div>
            <ChevronRight size={18} />
          </button>
        ))}
      </div>
    </section>
  );
}
