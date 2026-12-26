import { useEffect, useState } from "react";
import {
  MapContainer,
  Rectangle,
  ScaleControl,
  Tooltip as CellTip,
} from "react-leaflet";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, MapPinned, ChartNoAxesCombined } from "lucide-react";

const api = "/api/v1/analytics/";
const names: Record<string, string> = {
  nearest: "Nearest unit",
  network: "Legal access",
  posterior: "Most likely",
  onequestion: "OneQuestion",
  fastest: "Fastest pair",
  stationary: "Stationary",
  information: "Most informative",
  no_question: "No questions",
};
type Value = number | null;
interface Metric {
  policy: string;
  mean_s: Value;
  p90_s: Value;
  wrong: Value;
  questions: number;
  excluded: number;
  confirmations: number;
  confirmed_accuracy: Value;
  shared: number;
  delta_s: Value;
  low: Value;
  high: Value;
  pairs: number;
  trials: number;
  empty: number;
  missed: number;
  arrived: number;
  regret_s: Value;
  expected_regret_s: Value;
  extra_m: Value;
}
type Point = { policy: string; [key: string]: number | string | null };
type Report = {
  trials: number;
  primary: string[];
  seed: number;
  graphs: Record<string, string>;
  metrics: Metric[];
  histogram: Point[];
  uncertainty: Point[];
  sensitivity: Point[];
  failures: Record<string, Record<string, number>>;
};
type HeatCell = {
  id: string;
  lat: number;
  lon: number;
  n: number;
  ambiguous: number;
  rate: number;
};
type Source = [string, string, number, number, number, number, number];
const mint = "#54e4be",
  blue = "#97baff",
  border = "#303b47",
  muted = "#b2c0d0";
const nice = (n: Value, unit = "") => (n === null ? "—" : n.toFixed(1) + unit);
const pct = (n: Value) => nice(n === null ? null : n * 100, "%");
const tooltip = {
  backgroundColor: "#101820",
  border: "1px solid " + border,
  color: "#f3f7ff",
  borderRadius: 8,
};
const size = { width: 360, height: 210 };

function useReport<T>(path: string) {
  const [loaded, setLoaded] = useState<{
    path: string;
    data?: T;
    error?: string;
  }>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort("timeout"), 12000);
    setLoaded(undefined);
    fetch(api + path, { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok)
          throw new Error((await res.json()).detail || "Report unavailable");
        const data: T = await res.json();
        if (!controller.signal.aborted) setLoaded({ path, data });
      })
      .catch((err) => {
        if (controller.signal.reason === "timeout")
          setLoaded({ path, error: "Timed out" });
        else if (!controller.signal.aborted)
          setLoaded({ path, error: String(err.message) });
      })
      .finally(() => clearTimeout(timer));
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [path, retry]);
  const result = loaded?.path === path ? loaded : undefined;
  const pending = result?.error ? (
    <p role="alert">
      {result.error} <button onClick={() => setRetry(retry + 1)}>Retry</button>
    </p>
  ) : (
    <p role="status">Loading simulation results…</p>
  );
  return { data: result?.data, pending };
}

function TrialList({ path }: { path: string }) {
  const { data, pending } = useReport<Source[]>(path);
  if (!data) return pending;
  return (
    <div
      className="oq-table"
      style={{ maxHeight: 244 }}
      tabIndex={0}
      role="region"
      aria-label="Synthetic observations in selected cell"
    >
      <table>
        <caption>{data.length} synthetic observations in this cell</caption>
        <thead>
          <tr>
            <th>Trial</th>
            <th>Hour</th>
            <th>GPS σ</th>
            <th>Sites</th>
            <th>Latitude</th>
            <th>Longitude</th>
          </tr>
        </thead>
        <tbody>
          {data.map(([id, , lat, lon, h, sigma, n]) => (
            <tr key={id}>
              <td>{id}</td>
              <td>{h}</td>
              <td>{sigma} m</td>
              <td>{n}</td>
              <td>{lat.toFixed(5)}</td>
              <td>{lon.toFixed(5)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Heatmap({ study, layouts }: { study: string; layouts: string[] }) {
  const [scenario, setScenario] = useState("");
  const [metres, setMetres] = useState(500);
  const [minimum, setMinimum] = useState(3);
  const [period, setPeriod] = useState(0);
  const [selected, select] = useState("");
  const times = ["All hours", "00–05", "06–11", "12–17", "18–23"];
  const filters =
    "heat/" +
    study +
    "?size=" +
    metres +
    "&minimum=" +
    minimum +
    "&scenario=" +
    scenario +
    (period ? "&start=" + (period - 1) * 6 + "&end=" + (period * 6 - 1) : "");
  const { data, pending } = useReport<HeatCell[]>(filters);
  const cell = data?.find((c) => c.id === selected) ?? data?.[0];
  const dy = metres / 222390,
    dx = metres / 208978;
  const ys = data?.map((c) => c.lat) ?? [],
    xs = data?.map((c) => c.lon) ?? [];
  return (
    <section className="oq-tile">
      <h3>Simulated ambiguity frequency</h3>
      <p>
        Share of GPS observations with multiple candidate roads, including empty
        shortlists in the denominator. This layer measures uncertainty only. It
        cannot estimate crash frequency.
      </p>
      <div className="oq-row">
        <label>
          Layout{" "}
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
          >
            <option value="">All</option>
            {layouts.map((id) => (
              <option key={id}>{id}</option>
            ))}
          </select>
        </label>
        <label>
          Time{" "}
          <select value={period} onChange={(e) => setPeriod(+e.target.value)}>
            {times.map((t, i) => (
              <option key={t} value={i}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Grid{" "}
          <select value={metres} onChange={(e) => setMetres(+e.target.value)}>
            {[100, 250, 500, 1000, 2000].map((m) => (
              <option key={m} value={m}>
                {m} m
              </option>
            ))}
          </select>
        </label>
        <label>
          Min. trials{" "}
          <select value={minimum} onChange={(e) => setMinimum(+e.target.value)}>
            {[1, 3, 5, 10, 25, 50, 100].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      </div>
      {!data ? (
        pending
      ) : !cell ? (
        <p role="status">No cells meet these filters.</p>
      ) : (
        <>
          <MapContainer
            key={filters}
            bounds={[
              [Math.min(...ys) - dy, Math.min(...xs) - dx],
              [Math.max(...ys) + dy, Math.max(...xs) + dx],
            ]}
            boundsOptions={{ padding: [15, 15] }}
            minZoom={8}
            maxZoom={19}
            style={{
              height: 365,
              margin: "15px 0",
              background: "#101820",
              borderRadius: 8,
              zIndex: 0,
            }}
          >
            <ScaleControl imperial={false} />
            {data.map((c) => (
              <Rectangle
                key={c.id}
                bounds={[
                  [c.lat - dy, c.lon - dx],
                  [c.lat + dy, c.lon + dx],
                ]}
                pathOptions={{
                  color: cell.id === c.id ? "white" : "#658096",
                  weight: cell.id === c.id ? 2 : 0.6,
                  fillColor: mint,
                  fillOpacity: 0.08 + 0.9 * c.rate,
                }}
                eventHandlers={{ click: () => select(c.id) }}
              >
                <CellTip>
                  {c.ambiguous} / {c.n} ambiguous · {pct(c.rate)}
                </CellTip>
              </Rectangle>
            ))}
          </MapContainer>
          <div className="oq-row">
            <small>
              0%{" "}
              <span
                style={{
                  display: "inline-block",
                  background: "linear-gradient(90deg,#20363a,#54e4be)",
                  width: 85,
                  height: 10,
                }}
              />{" "}
              100% ambiguous
            </small>
            <label>
              Cell{" "}
              <select value={cell.id} onChange={(e) => select(e.target.value)}>
                {data.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.lat.toFixed(4)}° N, {c.lon.toFixed(4)}° E
                  </option>
                ))}
              </select>
            </label>
            <strong>
              {cell.ambiguous} / {cell.n} ambiguous · {pct(cell.rate)}
            </strong>
          </div>
          <TrialList path={filters + "&cell=" + cell.id} />
        </>
      )}
    </section>
  );
}

function ComparisonChart({
  points,
  policy,
  x,
  y,
  percent = false,
}: {
  points: Point[];
  policy: string;
  x: string;
  y: string;
  percent?: boolean;
}) {
  const lines = policy === "network" ? ["network"] : ["network", policy];
  const rows = Array.from(new Set(points.map((d) => Number(d[x])))).map((v) => {
    const row: Record<string, number | null> = { x: v };
    for (const key of lines) {
      const value = points.find((d) => d[x] === v && d.policy === key)?.[y];
      row[key] =
        typeof value === "number"
          ? Number((value * (percent ? 100 : 1)).toFixed(2))
          : null;
    }
    return row;
  });
  const axes = (
    <>
      <CartesianGrid stroke={border} vertical={false} />
      <XAxis
        dataKey="x"
        stroke={muted}
        fontSize={11}
        axisLine={false}
        tickLine={false}
      />
      <YAxis
        stroke={muted}
        fontSize={11}
        width={48}
        axisLine={false}
        tickLine={false}
        unit={percent ? "%" : ""}
      />
      <Tooltip contentStyle={tooltip} cursor={{ fill: "#284155" }} />
    </>
  );
  return (
    <ResponsiveContainer height={210} initialDimension={size}>
      {x === "seconds" ? (
        <BarChart data={rows}>
          {axes}
          {lines.map((k, i) => (
            <Bar
              key={k}
              name={names[k]}
              dataKey={k}
              fill={i ? mint : blue}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      ) : (
        <LineChart
          data={rows}
          margin={{ left: 0, right: 20, top: 10, bottom: 0 }}
        >
          {axes}
          {lines.map((k, i) => (
            <Line
              key={k}
              name={names[k]}
              dataKey={k}
              strokeWidth={2.5}
              stroke={i ? mint : blue}
              strokeDasharray={i ? undefined : "4 4"}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      )}
    </ResponsiveContainer>
  );
}

function Results({ report }: { report: Report }) {
  const [policy, select] = useState("onequestion");
  const [showAll, toggle] = useState(false);
  const [measure, measureBy] = useState("error");
  const metrics = report.metrics.filter(
    (m) => showAll || report.primary.includes(m.policy),
  );
  const m = metrics.find((row) => row.policy === policy) ?? metrics[0];
  const measures: Record<string, string> = {
    error: "Wrong approach",
    mean_s: "Arrival (s)",
    questions: "Questions",
    confirmed_accuracy: "Confirmation accuracy",
  };
  const ci = metrics.map(({ policy, delta_s, low, high }) => ({
    name: names[policy],
    value: delta_s === null ? null : +delta_s.toFixed(2),
    whisker:
      low === null || high === null || delta_s === null
        ? null
        : [delta_s - low, high - delta_s],
  }));
  return (
    <>
      <section className="oq-tile">
        <div className="oq-row">
          <h3 style={{ flex: 1 }}>Paired outcomes</h3>
          <label>
            <input
              type="checkbox"
              checked={showAll}
              onChange={(e) => {
                toggle(e.target.checked);
                if (!e.target.checked) select("onequestion");
              }}
            />{" "}
            Show ablations
          </label>
        </div>
        <div
          className="oq-table"
          tabIndex={0}
          role="region"
          aria-label="Paired policy outcomes"
        >
          <table>
            <thead>
              <tr>
                <th>Inspect policy</th>
                <th>Arrivals</th>
                <th>Mean</th>
                <th>P90</th>
                <th>Wrong</th>
                <th>Questions</th>
                <th>Shared</th>
                <th>Unresolved</th>
              </tr>
            </thead>
            <tbody>
              {metrics.map((row) => (
                <tr key={row.policy} aria-selected={m.policy === row.policy}>
                  <th>
                    <button
                      aria-pressed={m.policy === row.policy}
                      onClick={() => select(row.policy)}
                    >
                      {names[row.policy]}
                    </button>
                    {!report.primary.includes(row.policy) && (
                      <small> · ablation</small>
                    )}
                  </th>
                  <td>{row.arrived}</td>
                  <td>{nice(row.mean_s, " s")}</td>
                  <td>{nice(row.p90_s, " s")}</td>
                  <td>{pct(row.wrong)}</td>
                  <td>{row.questions.toFixed(2)}</td>
                  <td>{pct(row.shared)}</td>
                  <td>{row.excluded}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          Times exclude unresolved trials. Wrong approaches are measured among
          commitments. Shared movement and questions use all trials.
        </p>
        <div className="oq-row">
          <strong style={{ color: mint }}>{names[m.policy]}</strong>{" "}
          <span>{m.pairs} paired arrivals</span>
          <span>{nice(m.delta_s, " s")} vs legal access</span>
          <span>
            95% interval {nice(m.low)} to {nice(m.high, " s")}
          </span>
          <span>
            {m.confirmations} confirmations · {pct(m.confirmed_accuracy)}{" "}
            correct
          </span>
        </div>
        <details>
          <summary>Failures and regret</summary>
          <p>
            {Object.entries(report.failures[m.policy])
              .map(([k, v]) => k + " (" + v + ")")
              .join(" · ") || "No unresolved trials"}
          </p>
          <p>
            {m.empty} empty shortlists · {m.missed} missed truths including
            empty lists · {nice(m.regret_s, " s")} realised regret ·{" "}
            {nice(m.expected_regret_s, " s")} expected regret ·{" "}
            {nice(m.extra_m, " m")} signed distance difference
          </p>
        </details>
      </section>
      <div className="oq-row">
        <span style={{ color: blue }}>┄ Legal access</span>
        {m.policy !== "network" && (
          <span style={{ color: mint }}>━ {names[m.policy]}</span>
        )}
      </div>
      <div className="oq-grid">
        <section className="oq-tile">
          <h3>Arrival distribution</h3>
          <p>Arrivals per 30 s bin · 450 s and up grouped</p>
          <ComparisonChart
            points={report.histogram}
            policy={m.policy}
            x="seconds"
            y="n"
          />
        </section>
        <section className="oq-tile">
          <h3>Arrival difference vs legal access</h3>
          <p>Seconds · 95% bootstrap intervals by layout</p>
          <ResponsiveContainer
            height={showAll ? 320 : 210}
            initialDimension={size}
          >
            <BarChart layout="vertical" data={ci}>
              <CartesianGrid horizontal={false} stroke={border} />
              <XAxis
                type="number"
                fontSize={11}
                stroke={muted}
                axisLine={false}
              />
              <YAxis
                type="category"
                dataKey="name"
                stroke={muted}
                fontSize={11}
                width={108}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip contentStyle={tooltip} cursor={{ fill: "#284155" }} />
              <Bar
                dataKey="value"
                name="Difference (s)"
                fill="#399f90"
                isAnimationActive={false}
                barSize={16}
              >
                <ErrorBar
                  dataKey="whisker"
                  direction="x"
                  stroke="#edf8fc"
                  isAnimationActive={false}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </section>
        <section className="oq-tile">
          <div className="oq-row">
            <h3>GPS uncertainty</h3>
            <select
              aria-label="GPS response metric"
              value={measure}
              onChange={(e) => measureBy(e.target.value)}
            >
              {Object.entries(measures).map(([k, v]) => (
                <option value={k} key={k}>
                  {v}
                </option>
              ))}
            </select>
          </div>
          <p>By GPS σ in metres · gaps mean no observations</p>
          <ComparisonChart
            points={report.uncertainty}
            policy={m.policy}
            x="sigma"
            y={measure}
            percent={["error", "confirmed_accuracy"].includes(measure)}
          />
        </section>
        <section className="oq-tile">
          <h3>Review delay sensitivity</h3>
          <p>Mean arrival time by review delay · seconds</p>
          <ComparisonChart
            points={report.sensitivity}
            policy={m.policy}
            x="delay"
            y="mean_s"
          />
        </section>
      </div>
    </>
  );
}

export default function Analytics() {
  const [study, pick] = useState("heldout");
  const [map, setMap] = useState(false);
  const { data, pending } = useReport<Report>("summary/" + study);
  return (
    <div className="oq-analytics">
      <style>{`
      .oq-analytics {color:#edf4fb;display:grid;gap:16px;min-width:0;grid-template-columns:minmax(0,1fr);font-size:14px;line-height:1.55;font-variant-numeric:tabular-nums}
      .oq-analytics h2,.oq-analytics h3{font-weight:650;margin:0;letter-spacing:-.02em;font-size:17px}
      .oq-analytics h2{font-size:24px}
      .oq-analytics p,.oq-analytics small{color:#b2c0d0;font-size:13px;margin:8px 0 14px}
      .oq-analytics .oq-row{display:flex;align-items:center;flex-wrap:wrap;gap:10px 16px}
      .oq-analytics .oq-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:16px}
      .oq-analytics .oq-tile{border:1px solid #303b47;border-radius:12px;background:#19232e;padding:clamp(12px,2vw,20px);min-width:0}
      .oq-analytics .oq-row a,.oq-analytics button,.oq-analytics select{padding:6px 10px;border-radius:7px;border:1px solid #425369;background:#101820;color:#edf4fb;font-size:13px;display:inline-flex;align-items:center;gap:7px;cursor:pointer;max-width:100%}
      .oq-analytics button:hover,.oq-analytics button[aria-pressed=true]{background:#143a38;color:#54e4be;border-color:#54e4be}
      .oq-analytics .oq-table{overflow:auto;margin-top:12px}
      .oq-analytics table{width:100%;white-space:nowrap;text-align:right;font-size:14px;border-collapse:collapse}
      .oq-analytics td,.oq-analytics th{border-bottom:1px solid #303b47;padding:7px 10px;text-align:right}
      .oq-analytics :is(td,th):first-child{text-align:left;padding-left:0}
      .oq-analytics th{font-size:13px;color:#b2c0d0;font-weight:500}
      .oq-analytics tr[aria-selected=true]{color:#54e4be}
      .oq-analytics summary{cursor:pointer;margin-top:10px;color:#cddbec}
    `}</style>
      <div className="oq-row">
        <h2 style={{ flex: "1 0 190px" }}>Performance Lab</h2>
        <select
          aria-label="Evaluation set"
          value={study}
          onChange={(e) => pick(e.target.value)}
        >
          <option value="heldout">Held-out layouts</option>
          <option value="stress">Scenario stress test</option>
          <option value="smoke">Smoke test</option>
        </select>
        <a href={api + "export/" + study} download>
          <Download size={15} /> CSV
        </a>
        <a
          href={api + "summary/" + study}
          download={"simulation-" + study + ".json"}
        >
          JSON
        </a>
      </div>
      {data ? (
        <>
          <div className="oq-row">
            <button aria-pressed={!map} onClick={() => setMap(false)}>
              <ChartNoAxesCombined size={16} /> Policies
            </button>
            <button aria-pressed={map} onClick={() => setMap(true)}>
              <MapPinned size={16} /> Ambiguity heatmap
            </button>
            <small>
              Synthetic simulation · {data.trials.toLocaleString()} paired
              trials · {Object.keys(data.graphs).length} layouts · seed{" "}
              {data.seed}
            </small>
          </div>
          {map ? (
            <Heatmap
              key={study}
              study={study}
              layouts={Object.keys(data.graphs)}
            />
          ) : (
            <Results report={data} />
          )}
        </>
      ) : (
        pending
      )}
    </div>
  );
}
