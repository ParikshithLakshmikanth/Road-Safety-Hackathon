import { useState } from "react";
import { Search, ChevronRight, Play } from "lucide-react";
import { type Case, labels } from "./domain";
import Corridor from "./Corridor";
const playlist = ["S01", "S02", "S06", "S21", "S22", "S45", "S50"];
const filters = [
  "environment",
  "difficulty",
  "ambiguity",
  "language",
  "source",
  "fleet",
] as const;
export default function Library({
  items,
  start,
}: {
  items: Case[];
  start: (id: string) => void;
}) {
  const [q, setQ] = useState(""),
    [extra, setExtra] = useState<Record<string, string>>({});
  const hits = items.filter(
    (x) =>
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
      <div className="bar">
        <strong>Guided demo</strong>
        {playlist.map((id) => (
          <button key={id} onClick={() => start(id)}>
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
            {[...new Set(items.flatMap((x) => x[k]))].sort().map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        ))}
      </div>
      {!hits.length && <p>No matching incidents. Try fewer filters.</p>}
      <div className="casegrid">
        {hits.map((x) => (
          <button key={x.id} data-case={x.id} onClick={() => start(x.id)}>
            <div>
              <span className="code">{x.id}</span>
              <b>{x.title}</b>
              <aside>
                {x.environment} · {x.ambiguity} · {x.difficulty} ·{" "}
                {labels[x.language as keyof typeof labels]}
              </aside>
            </div>
            <ChevronRight size={18} />
          </button>
        ))}
      </div>
    </section>
  );
}
