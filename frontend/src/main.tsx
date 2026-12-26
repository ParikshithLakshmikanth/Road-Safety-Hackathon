import { useState, useEffect, useRef, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  MapPinned,
  LayoutGrid,
  ChartNoAxesCombined,
  History,
  Play,
  Pause,
  SkipForward,
  RotateCcw,
  Globe2,
  Timer,
  CornerUpRight,
  Mic,
  ArrowRight,
  ChevronDown,
  Ambulance,
  Radio,
  ShieldCheck,
  Route,
  Clock3,
  MessageCircleQuestion,
  Check,
  TriangleAlert,
  Download,
  GitFork,
} from "lucide-react";
import {
  type Catalog,
  type Ref,
  type Snap,
  type Send,
  type RecordLine,
  api,
  describeError,
  RequestError,
  time,
  newer,
  labels,
  colors,
  pct,
  stamp,
} from "./domain";
import RoadMap from "./Map";
import Library from "./Library";
import Inspector from "./Inspector";
import "@fontsource-variable/inter";
import "./style.css";
const Analytics = lazy(() => import("./Analytics"));
const nav = ["Command centre", "Scenarios", "Performance", "Replay"];
const icons = [MapPinned, LayoutGrid, ChartNoAxesCombined, History];
const clock = crypto.randomUUID();
function App() {
  const [cat, setCat] = useState<Catalog>(),
    [s, set] = useState<Snap>(),
    [ref, setRef] = useState<Ref>(),
    [list, setList] = useState<Ref[]>([]);
  const [page, go] = useState(0),
    [tab, open] = useState("Decision"),
    [chosen, choose] = useState(-1),
    [target, targetSite] = useState("");
  const [busy, lock] = useState(false),
    [online, connect] = useState(false),
    [error, warn] = useState(""),
    [play, run] = useState(false),
    [speed, pace] = useState(5);
  const [history, timeline] = useState<RecordLine[]>([]),
    [frame, scrub] = useState<Snap>();
  const [opening, setOpening] = useState<string>(),
    [failure, setFailure] = useState<{ scenario: string; message: string }>(),
    [unavailable, setUnavailable] = useState(false);
  const launches = useRef(new Map<string, string>());
  const revision = useRef(-1),
    active = useRef(""),
    working = useRef(false);
  function accept(snap: Snap) {
    if (active.current !== snap.id) return;
    revision.current = Math.max(revision.current, snap.revision);
    set((prev) => newer(prev, snap));
  }
  function attach(r: Ref, snap: Snap) {
    run(false);
    warn("");
    setFailure(undefined);
    setUnavailable(false);
    connect(false);
    open("Decision");
    choose(-1);
    targetSite("");
    scrub(undefined);
    active.current = r.id;
    revision.current = snap.revision;
    setRef(r);
    set(snap);
    window.scrollTo(0, 0);
    const queue: Ref[] = JSON.parse(sessionStorage.queue || "[]");
    const next = [r, ...queue.filter((x) => x.id !== r.id)].slice(0, 50);
    setList(next);
    sessionStorage.queue = JSON.stringify(next);
    go(0);
  }
  async function resume(r: Ref) {
    if (working.current) return;
    working.current = true;
    lock(true);
    run(false);
    try {
      attach(r, await api<Snap>("incidents/" + r.id, r.token));
    } catch (e) {
      if (e instanceof RequestError && e.status === 403) {
        const message =
          "This saved incident belongs to a different or reset simulator. Choose a scenario to start a new exercise.";
        if (!s) {
          setUnavailable(true);
          go(1);
        }
        warn(message);
      } else warn(describeError(e));
    } finally {
      working.current = false;
      lock(false);
    }
  }
  async function start(scenario: string) {
    if (working.current) return;
    working.current = true;
    lock(true);
    setOpening(scenario);
    warn("");
    setFailure(undefined);
    try {
      const scope =
        sessionStorage.scope ?? (sessionStorage.scope = crypto.randomUUID());
      const key =
        launches.current.get(scenario) ??
        (crypto.randomUUID() + crypto.randomUUID()).replaceAll("-", "");
      launches.current.set(scenario, key);
      const { token, state } = await api<{ token: string; state: Snap }>(
        "incidents",
        key,
        { scenario, scope },
      );
      if (state.scenario !== scenario || state.v !== 1)
        throw Error("Unexpected scenario response. Refresh the page.");
      launches.current.delete(scenario);
      attach({ token, id: state.id, scenario }, state);
    } catch (e) {
      setFailure({ scenario, message: describeError(e) });
      go(1);
    } finally {
      setOpening(undefined);
      working.current = false;
      lock(false);
    }
  }
  useEffect(() => {
    api<Catalog>("catalog")
      .then((c) => {
        setCat(c);
        const prev = JSON.parse(sessionStorage.queue || "[]")[0];
        return prev ? resume(prev) : start("S01");
      })
      .catch((e) => warn(describeError(e)));
  }, []);
  useEffect(() => {
    if (!ref) return;
    let closed = false,
      ws: WebSocket,
      timer: number,
      attempt = 0;
    function listen() {
      const socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/v1/incidents/" +
          ref!.id +
          "/events",
      );
      ws = socket;
      socket.onopen = () => socket.send(ref!.token);
      socket.onmessage = async (e) => {
        const m = JSON.parse(e.data);
        if (closed || socket !== ws || m.v !== 1 || m.id !== ref!.id) return;
        if (
          m.kind === "snapshot" ||
          (m.revision > revision.current && !working.current)
        ) {
          try {
            const latest = await api<Snap>("incidents/" + ref!.id, ref!.token);
            if (closed || socket !== ws || socket.readyState !== WebSocket.OPEN)
              return;
            accept(latest);
          } catch {
            if (!closed && socket === ws) socket.close();
            return;
          }
        }
        if (!closed && socket === ws && socket.readyState === WebSocket.OPEN) {
          connect(true);
          attempt = 0;
        }
      };
      socket.onclose = (event) => {
        if (!closed && socket === ws) {
          connect(false);
          run(false);
          if (event.code === 1008) {
            setUnavailable(true);
            warn(
              "This incident is unavailable on the current server. Open Scenarios to begin a new exercise.",
            );
            return;
          }
          timer = window.setTimeout(
            listen,
            Math.min(8000, 500 * 2 ** attempt++) + Math.random() * 300,
          );
        }
      };
    }
    listen();
    return () => {
      closed = true;
      clearTimeout(timer);
      ws.close();
    };
  }, [ref]);
  const send: Send = async (kind, props = {}) => {
    if (!s || !ref || working.current || !online || page === 3) return;
    working.current = true;
    lock(true);
    warn("");
    if (kind !== "tick") run(false);
    try {
      const snap = await api<Snap>("incidents/" + s.id, ref.token, {
        v: 1,
        kind,
        key: crypto.randomUUID(),
        revision: s.revision,
        ...props,
      });
      accept(snap);
      choose(-1);
      targetSite("");
      if (["complete", "escalated", "hold", "discovered"].includes(snap.phase))
        run(false);
      if (kind === "reset") open("Decision");
    } catch (e) {
      warn(String(e));
      run(false);
      try {
        accept(await api<Snap>("incidents/" + s.id, ref.token));
      } catch {
        connect(false);
      }
    } finally {
      working.current = false;
      lock(false);
    }
  };
  useEffect(() => {
    if (play && !busy && online) {
      const id = setTimeout(
        () => send("tick", { seconds: speed, value: "auto", source: clock }),
        1000,
      );
      return () => clearTimeout(id);
    }
  }, [s, play, speed, busy, online]);
  async function replay(n: number) {
    if (!ref) return;
    try {
      scrub(
        await api<Snap>(
          "incidents/" + ref.id + "/history?revision=" + n,
          ref.token,
        ),
      );
      choose(-1);
    } catch (e) {
      warn(String(e));
    }
  }
  async function navigate(i: number) {
    run(false);
    go(i);
    scrub(undefined);
    open("Decision");
    choose(-1);
    if (i === 3 && ref)
      try {
        timeline(
          await api<RecordLine[]>(
            "incidents/" + ref.id + "/history",
            ref.token,
          ),
        );
      } catch (e) {
        warn(String(e));
      }
  }
  const v = frame ?? s;
  if (cat && !s && page === 1)
    return (
      <>
        <header>
          <div className="brand">OneQuestion</div>
          <span className="down">Simulation</span>
        </header>
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        <Library
          items={cat.items}
          start={start}
          opening={opening}
          failure={failure}
          offline={!unavailable}
        />
      </>
    );
  if (!v || !cat || !s)
    return (
      <div className="startup">
        <Activity />
        {error || "Preparing simulation…"}
        {error && <button onClick={() => location.reload()}>Retry</button>}
      </div>
    );
  const g = v.scene,
    d = v.decision,
    w = d.window,
    scenario = cat.items.find((x) => x.id === v.scenario)!;
  const pack = cat.packs[v.language],
    q = d.questions.find((q) => q.id === d.ask),
    idx = v.selected ?? d.best ?? -1,
    pick = chosen < 0 ? idx : chosen,
    a = g.actions[pick],
    best = g.actions[idx];
  const assumed =
    target || g.candidates.find((c) => c.id !== a?.site)?.id || a?.site || "A";
  const done = v.phase === "complete" || v.phase === "escalated",
    read = page === 3;
  const name = (id: string) => g.candidates.find((c) => c.id === id)?.name;
  const select = (i: number) => {
    const action = g.actions.findIndex(
      (x) => x.site === g.candidates[i]?.id && x.unit === a?.unit,
    );
    if (action >= 0) choose(action);
  };
  const unitProps = { value: (s.blocked as string[]).join(",") };
  const script = v.scriptAvailable as { script: boolean; alt: boolean };
  const exportLog = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob(
        [
          JSON.stringify(
            { simulation: true, scenario: v.scenario, graph: v.graph, history },
            null,
            2,
          ),
        ],
        { type: "application/json" },
      ),
    );
    link.download = v.scenario + "-simulation.json";
    link.click();
    URL.revokeObjectURL(link.href);
  };
  return (
    <>
      <header>
        <div className="brand">
          <div className="logo">
            <GitFork strokeWidth={3} size={21} />
          </div>
          OneQuestion
        </div>
        <nav>
          {nav.map((title, i) => {
            const Icon = icons[i];
            return (
              <button
                key={title}
                aria-current={page === i ? "page" : undefined}
                disabled={!!opening}
                onClick={() => navigate(i)}
              >
                <Icon size={17} />
                {title}
              </button>
            );
          })}
        </nav>
        <div className="status">
          <span className={online ? "connected" : "down"}>
            <Radio size={14} />
            {online ? "Simulation" : "Offline"}
          </span>
          <div className="avatar">OP</div>
        </div>
      </header>
      {error && (
        <div role="alert" className="error">
          {error}
          <button onClick={() => warn("")}>Dismiss</button>
        </div>
      )}
      {page === 1 ? (
        <Library
          items={cat.items}
          start={start}
          opening={opening}
          failure={failure}
          offline={!online && !unavailable}
        />
      ) : page === 2 ? (
        <div className="p-6">
          <Suspense fallback={<p>Loading reports…</p>}>
            <Analytics />
          </Suspense>
        </div>
      ) : (
        <main>
          <div className="heading">
            <div className="title">
              <button className="code" onClick={() => navigate(1)}>
                {v.scenario}
                <ChevronDown size={14} />
              </button>
              <h1>{scenario.title}</h1>
              <span className="badge">{scenario.ambiguity}</span>
            </div>
            <div className="tools">
              <label className="queue">
                <span>Incident queue</span>
                <select
                  aria-label="Incident queue"
                  disabled={busy}
                  value={v.id}
                  onChange={(e) =>
                    resume(list.find((x) => x.id === e.target.value)!)
                  }
                >
                  {list.map((r, i) => (
                    <option key={r.id} value={r.id}>
                      {r.scenario} · #{list.length - i}
                    </option>
                  ))}
                </select>
              </label>
              <button onClick={() => navigate(read ? 0 : 3)}>
                <History size={15} />
                {read ? "Return to live" : "Replay"}
              </button>
            </div>
          </div>
          <div
            className="workspace"
            data-revision={v.revision}
            data-phase={v.phase}
            data-scenario={v.scenario}
          >
            <div className="left">
              <div className="mapbox">
                <RoadMap
                  key={v.id + v.graph}
                  {...{
                    s: v,
                    pick,
                    compare: tab === "Compare",
                    target: assumed,
                    select,
                  }}
                />
                <div className="mapoverlay">
                  <div className="eyebrow">
                    <GitFork size={15} />
                    {v.discovery
                      ? "Recovery"
                      : v.phase === "committed" || v.phase === "complete"
                        ? "Approach"
                        : "Verification window"}
                  </div>
                  <div>
                    {v.discovery ||
                    v.phase === "committed" ||
                    v.phase === "complete" ? (
                      <>
                        <strong>{best ? stamp(best.seconds) : "—"}</strong>
                        <span>
                          {v.phase === "complete"
                            ? "Arrived"
                            : v.phase === "discovered"
                              ? "Awaiting approval"
                              : "Remaining"}
                        </span>
                      </>
                    ) : (
                      <>
                        <strong>{stamp(w.usable)}</strong>
                        <span>
                          {w.seconds
                            ? (w.checkpoint ? "Checkpoint in " : "Fork in ") +
                              time(w.seconds)
                            : "No shared path"}
                        </span>
                      </>
                    )}
                  </div>
                </div>
                <div className="transport">
                  {!read ? (
                    <>
                      <button
                        aria-label={play ? "Pause" : "Play"}
                        className="play"
                        disabled={!online || done || v.stale}
                        onClick={() => run(!play)}
                      >
                        {play ? (
                          <Pause size={15} />
                        ) : (
                          <Play fill="currentColor" size={14} />
                        )}
                      </button>
                      <button
                        aria-label="Step"
                        disabled={busy || done || !online || v.stale}
                        onClick={() =>
                          send("tick", { seconds: speed, source: clock })
                        }
                      >
                        <SkipForward size={16} />
                      </button>
                      <button
                        aria-label="Reset"
                        disabled={busy || !online}
                        onClick={() => send("reset")}
                      >
                        <RotateCcw size={15} />
                      </button>
                      <strong>{stamp(v.elapsed)}</strong>
                      <select
                        aria-label="Simulation speed"
                        value={speed}
                        onChange={(e) => pace(+e.target.value)}
                      >
                        {[1, 5, 8, 10, 30, 45, 120].map((x) => (
                          <option key={x} value={x}>
                            {x}×
                          </option>
                        ))}
                      </select>
                      <span className="ml-auto truncate">{v.message}</span>
                    </>
                  ) : (
                    <>
                      <History size={18} />
                      Replay{" "}
                      <input
                        type="range"
                        aria-label="Revision"
                        min={0}
                        max={Math.max(0, history.length - 1)}
                        value={v.revision}
                        onChange={(e) => replay(+e.target.value)}
                      />
                      <strong>{stamp(v.elapsed)}</strong>
                      <button onClick={exportLog}>
                        <Download size={15} />
                        Export
                      </button>
                    </>
                  )}
                </div>
              </div>
              <section className="panel fleet">
                <div className="row">
                  <h2>
                    <Ambulance size={18} />
                    Response units
                  </h2>
                  <span>
                    {g.units.filter((u) => u.available).length} available
                  </span>
                </div>
                <div className="fleetrow th">
                  <span>Unit</span>
                  <span>GPS distance</span>
                  <span>Approach</span>
                  <span>ETA range</span>
                </div>
                {g.units.map((u) => {
                  const x = g.actions
                    .filter((x) => x.unit === u.id)
                    .sort(
                      (x, y) =>
                        (d.losses[g.actions.indexOf(x)] ?? Infinity) -
                        (d.losses[g.actions.indexOf(y)] ?? Infinity),
                    )[0];
                  return (
                    <button
                      className="fleetrow"
                      key={u.id}
                      disabled={!x}
                      onClick={() => choose(g.actions.indexOf(x))}
                    >
                      <strong>
                        <i />
                        {u.id}
                        {u.id === best?.unit && <Check size={14} />}
                      </strong>
                      <span>{(u.distance / 1000).toFixed(2)} km</span>
                      <span>
                        {x
                          ? name(x.site)
                          : u.available
                            ? "Standby"
                            : "Unavailable"}
                      </span>
                      <b>
                        {x
                          ? time(x.seconds / 1.2) +
                            " – " +
                            time(x.seconds / 0.8)
                          : "—"}
                      </b>
                    </button>
                  );
                })}
              </section>
            </div>
            <section className="panel side">
              {read ? (
                <div className="inspect">
                  <h2>Decision replay</h2>
                  <p>
                    Revision {v.revision} · {v.phase} ·{" "}
                    {best
                      ? best.unit + " → " + name(best.site)
                      : "No feasible action"}
                  </p>
                  {g.candidates.map((c, i) => (
                    <p key={c.id}>
                      {c.name} · {pct(d.p[i])}
                    </p>
                  ))}
                  {history.map((r) => (
                    <button
                      key={r.revision}
                      onClick={() => replay(r.revision)}
                      className={
                        "event " + (v.revision === r.revision ? "active" : "")
                      }
                    >
                      <strong>
                        {stamp(r.elapsed)} · {r.kind}
                      </strong>
                      <span>{r.message}</span>
                      <span>
                        {r.p?.map(pct).join(" / ")} {r.approval}
                      </span>
                    </button>
                  ))}
                </div>
              ) : (
                <>
                  <div className="tabs">
                    {["Decision", "Incident", "Engine", "Compare"].map((t) => (
                      <button
                        key={t}
                        aria-pressed={tab === t}
                        onClick={() => {
                          open(t);
                          choose(-1);
                          targetSite("");
                        }}
                      >
                        {t}
                      </button>
                    ))}
                  </div>
                  <fieldset disabled={busy || !online} className="content">
                    {tab !== "Decision" ? (
                      <Inspector
                        {...{
                          s: v,
                          send,
                          tab,
                          pick,
                          setPick: choose,
                          target: assumed,
                          setTarget: targetSite,
                          pack,
                        }}
                      />
                    ) : (
                      <>
                        <div className="recommend">
                          <div className="eyebrow">
                            <Route size={16} />
                            {done
                              ? "Outcome"
                              : d.escalate
                                ? "Review required"
                                : v.phase === "committed"
                                  ? "Approved approach"
                                  : "Recommended approach"}
                          </div>
                          <div className="row">
                            <h2 data-testid="recommend">
                              {best ? name(best.site) : "No legal approach"}
                            </h2>
                            <strong>{time(best?.seconds)}</strong>
                          </div>
                          <div className="row">
                            <span>
                              {best
                                ? best.unit +
                                  " · " +
                                  (best.meters / 1000).toFixed(2) +
                                  " km"
                                : "Manual coordination"}
                            </span>
                            <span>Direct ETA</span>
                          </div>
                        </div>
                        <div className="part">
                          <div className="row">
                            <h2>
                              {v.discovery
                                ? "Confirmed location"
                                : "Possible locations"}
                            </h2>
                            <span>GPS ±{g.radius} m</span>
                          </div>
                          {!!g.missed && (
                            <p>
                              Probabilities cover listed roads only. A second
                              report suggests a site outside this radius. Widen
                              the search in Incident or escalate.
                            </p>
                          )}
                          {g.candidates.map((c, i) => (
                            <button
                              className="chance"
                              key={c.id}
                              onClick={() => select(i)}
                            >
                              <span
                                className="letter"
                                style={{ color: colors[i] }}
                              >
                                {c.id}
                              </span>
                              <span>{c.name}</span>
                              <i>
                                <b
                                  style={{
                                    background: colors[i],
                                    width: pct(d.p[i]),
                                  }}
                                />
                              </i>
                              <strong>{pct(d.p[i])}</strong>
                            </button>
                          ))}
                          {best && g.candidates.length > 1 && (
                            <button
                              className="risk"
                              onClick={() => open("Compare")}
                            >
                              <TriangleAlert size={15} />
                              Wrong approach · up to +
                              {time(
                                Math.max(
                                  ...Object.values(best.outcomes).map(
                                    (x) =>
                                      (x.seconds ?? best.seconds) -
                                      best.seconds,
                                  ),
                                ),
                              )}
                              <ArrowRight size={15} />
                            </button>
                          )}
                        </div>
                        <div className="part question">
                          {done ? (
                            <>
                              <h2>{v.message}</h2>
                              <p>
                                {v.result
                                  ? "Arrival " +
                                    time(Number(v.result.arrival)) +
                                    " · " +
                                    v.result.via +
                                    " · site " +
                                    v.result.site
                                  : "Awaiting manual review"}
                              </p>
                              <button onClick={() => navigate(3)}>
                                Review timeline
                              </button>
                            </>
                          ) : v.phase === "discovered" && v.discovery ? (
                            <>
                              <h2>Wrong approach confirmed</h2>
                              <p>
                                {v.discovery.unit} reached {v.discovery.site} at{" "}
                                {stamp(v.discovery.at)}. The scene is at{" "}
                                {v.discovery.target}.{" "}
                                {best
                                  ? "Inspect a route below or approve the fastest option."
                                  : "No recovery route available. Escalate for review."}
                              </p>
                              {g.actions.map((route, i) => (
                                <button
                                  key={route.unit}
                                  className={i === pick ? "active" : ""}
                                  onClick={() => {
                                    choose(i);
                                    open("Engine");
                                  }}
                                >
                                  {route.unit === v.discovery?.unit
                                    ? "Continue"
                                    : "Reassign"}{" "}
                                  · {route.unit} · {time(route.seconds)}
                                </button>
                              ))}
                            </>
                          ) : v.phase === "committed" ? (
                            <>
                              <h2>Approach authorised</h2>
                              <p>
                                {v.stale
                                  ? "Resynchronise telemetry in Incident before moving."
                                  : "Use play or step to advance the simulation."}
                              </p>
                              <button
                                disabled={v.stale}
                                onClick={() =>
                                  send("tick", { seconds: 600, source: clock })
                                }
                              >
                                Advance to arrival
                              </button>
                              <button onClick={() => send("escalate")}>
                                Escalate
                              </button>
                            </>
                          ) : (
                            <>
                              <div className="row">
                                <h2>
                                  <MessageCircleQuestion size={18} />{" "}
                                  {q
                                    ? "Ask the caller"
                                    : "No question suggested"}
                                </h2>
                                <label className="language">
                                  <Globe2 size={14} />
                                  <select
                                    aria-label="Caller language"
                                    value={v.language}
                                    onChange={(e) =>
                                      send("language", {
                                        language: e.target
                                          .value as Snap["language"],
                                      })
                                    }
                                  >
                                    {Object.entries(labels).map(([id, l]) => (
                                      <option key={id} value={id}>
                                        {l}
                                      </option>
                                    ))}
                                  </select>
                                </label>
                              </div>
                              {q ? (
                                <>
                                  <h3 lang={v.language}>
                                    {pack[q.kind].replace("{label}", q.label)}
                                  </h3>
                                  <div className="benefit">
                                    <span>
                                      <Clock3 size={13} />
                                      {q.duration}s to ask
                                    </span>
                                    <span>Saves ~{time(q.value)} net</span>
                                  </div>
                                  <div className="answers">
                                    {(["yes", "no", "unsure"] as const).map(
                                      (answer) => (
                                        <button
                                          key={answer}
                                          data-answer={answer}
                                          onClick={() =>
                                            send("answer", {
                                              question: q.id,
                                              answer,
                                            })
                                          }
                                        >
                                          {pack[answer]}
                                        </button>
                                      ),
                                    )}
                                    <select
                                      aria-label="Other answers"
                                      value=""
                                      onChange={(e) =>
                                        send("answer", {
                                          question: q.id,
                                          answer: e.target.value as "blind",
                                        })
                                      }
                                    >
                                      <option value="" disabled>
                                        •••
                                      </option>
                                      {[
                                        "unavailable",
                                        "left",
                                        "blind",
                                        "conflict",
                                      ].map((k) => (
                                        <option key={k} value={k}>
                                          {pack[k]}
                                        </option>
                                      ))}
                                    </select>
                                  </div>
                                </>
                              ) : (
                                <p>
                                  {d.reason}{" "}
                                  {d.escalate && (
                                    <button onClick={() => open("Incident")}>
                                      Review evidence
                                    </button>
                                  )}
                                </p>
                              )}
                              <div className="script">
                                <small>{pack.review}</small>
                                <button
                                  disabled={!script.script}
                                  onClick={() => send("script")}
                                >
                                  <Mic size={13} />
                                  Scripted
                                </button>
                                <button
                                  disabled={!script.alt}
                                  onClick={() =>
                                    send("script", { branch: "alt" })
                                  }
                                >
                                  Alternate
                                </button>
                              </div>
                              {v.observations.length > 0 && (
                                <p className="mt-3 text-sm" role="status">
                                  {v.message} · expected remaining arrival{" "}
                                  {time(d.loss)}
                                </p>
                              )}
                            </>
                          )}
                        </div>
                      </>
                    )}
                  </fieldset>
                  {!done && v.phase !== "committed" && (
                    <div className="foot">
                      <div className="row">
                        <button
                          className="sub"
                          disabled={!online || busy || !w.allowed}
                          title={w.reason}
                          onClick={() => send("share", unitProps)}
                        >
                          <CornerUpRight size={16} />
                          Start shared path
                        </button>
                        <button
                          disabled={!online || busy}
                          onClick={() => send("escalate")}
                        >
                          Escalate
                        </button>
                      </div>
                      <button
                        className="primary"
                        disabled={!online || busy || !best || d.escalate}
                        onClick={() => send("approve", unitProps)}
                      >
                        <ShieldCheck size={18} />
                        Approve {best?.unit}{" "}
                        {v.discovery ? "recovery" : "approach"}
                        <ArrowRight size={17} />
                      </button>
                      {!w.allowed && (
                        <small>
                          {v.phase === "moving"
                            ? "Moving on approved segment"
                            : v.phase === "hold"
                              ? "Holding before divergence"
                              : w.reason}
                        </small>
                      )}
                    </div>
                  )}
                </>
              )}
            </section>
          </div>
        </main>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
