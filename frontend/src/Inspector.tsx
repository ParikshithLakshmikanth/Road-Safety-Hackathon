import { useState } from "react";
import { type Send, type Snap, time, pct } from "./domain";
export default function Inspector({
  s,
  tab,
  send,
  pick,
  setPick,
  target,
  setTarget,
  pack,
}: {
  s: Snap;
  tab: string;
  send: Send;
  pick: number;
  setPick: (i: number) => void;
  target: string;
  setTarget: (id: string) => void;
  pack: Record<string, string>;
}) {
  const g = s.scene,
    d = s.decision,
    a = g.actions[pick],
    o = a?.outcomes[target];
  const [reason, setReason] = useState("");
  const field = (
    <input
      value={reason}
      onChange={(e) => setReason(e.target.value)}
      placeholder="Record a reason"
      maxLength={150}
    />
  );
  const backup = o?.backup as { unit: string; seconds: number } | undefined;
  const reviewable = ["review", "hold", "moving"].includes(s.phase);
  if (tab === "Incident")
    return (
      <div className="inspect">
        <h2>Incident intelligence</h2>
        <p>
          GPS ±{g.radius} m · {g.gps.map((x) => x.toFixed(5)).join(", ")}
        </p>
        {g.notes.map((note) => (
          <p key={note}>{note}</p>
        ))}
        {g.candidates.map((c, i) => (
          <article key={c.id}>
            <b>
              {c.id} · {c.name} / {pct(d.p[i])}
            </b>
            <p>
              {c.evidence.join(" · ")} · {c.direction} · {c.edge}
            </p>
            <p>
              Access {c.access.join(", ")} · quality {pct(c.quality)} ·{" "}
              {Number(c.last_m)} m beyond access
            </p>
          </article>
        ))}
        <h3>Witness history</h3>
        {!s.observations.length && <p>No witness answers yet</p>}
        {s.observations.map((x, i) => (
          <p key={i}>
            {x.source} · {x.question} · {x.language} · {x.answer}{" "}
            {x.ignored ? "(duplicate ignored)" : ""}
          </p>
        ))}
        {reviewable && s.observations.length > 0 && (
          <div className="bar">
            <button
              onClick={() =>
                send("report", { source: "witness-2", answer: "yes" })
              }
            >
              Second witness · Yes
            </button>
            <button
              onClick={() =>
                send("report", { source: "witness-2", answer: "no" })
              }
            >
              Second witness · No
            </button>
          </div>
        )}
        {field}
        <button
          disabled={!reviewable || !reason.trim()}
          onClick={() => send("review", { reason })}
        >
          Record review
        </button>
        <h3>Simulation controls</h3>
        <div className="bar">
          {s.changes.length > 0 &&
            ["base", ...s.changes].map((value) => (
              <button
                key={value}
                disabled={
                  s.mode === value ||
                  !!s.discovery ||
                  (!reviewable && s.phase !== "committed")
                }
                onClick={() => send("change", { value })}
              >
                {value}
              </button>
            ))}
          <button onClick={() => send(s.stale ? "recover" : "stale")}>
            {s.stale ? "Resynchronise" : "Stale telemetry"}
          </button>
          {g.units.map((u) => (
            <button
              disabled={
                !u.available || !(reviewable || s.phase === "discovered")
              }
              key={u.id}
              onClick={() => send("withdraw", { value: u.id })}
            >
              Withdraw {u.id}
            </button>
          ))}
        </div>
        <p>
          Graph {s.graph.slice(0, 10)} · {s.model} · revision {s.revision}
        </p>
      </div>
    );
  if (tab === "Engine")
    return (
      <div className="inspect">
        <h2>Decision engine</h2>
        <p>
          {d.reason} · {d.entropy.toFixed(2)} bits uncertainty
        </p>
        <button disabled={!reviewable} onClick={() => send("depth")}>
          Lookahead · {s.depth} step{s.depth > 1 ? "s" : ""}
        </button>
        {d.questions.map((q) => (
          <article key={q.id}>
            <b>{pack[q.kind].replace("{label}", q.label)}</b>
            <p>
              {q.id === d.ask
                ? "Recommended"
                : q.value <= 0
                  ? "Cost exceeds saving"
                  : "Lower net value or stopped"}{" "}
              · {q.value.toFixed(1)}s net
            </p>
            <p>
              {q.reduction.toFixed(1)}s expected saving −{" "}
              {q.uncovered.toFixed(1)}s uncovered · {q.gain.toFixed(2)} bits
            </p>
            <p>
              {q.expected_duration.toFixed(2)}s mean response · {q.timeout}s
              timeout
            </p>
            <details>
              <summary>Likelihoods · {pct(q.reliability)} reliable</summary>
              <p>
                Yes group {q.partition.join(", ")} · quality {pct(q.quality)}
              </p>
              {Object.entries(q.likelihood).map(([a, p]) => (
                <p key={a}>
                  {pack[a]} ·{" "}
                  {p
                    .map((x, i) => g.candidates[i].id + " " + pct(x))
                    .join(" / ")}
                </p>
              ))}
            </details>
          </article>
        ))}
        <h3>Expected arrival by action</h3>
        <p>
          {s.discovery
            ? "Remaining travel from the stop or backup position."
            : "Each row includes recovery or backup at discovery."}
        </p>
        {g.actions.map((a, i) => (
          <button
            key={i}
            className={i === pick ? "active" : ""}
            onClick={() => setPick(i)}
          >
            {a.unit} → {a.site} · {time(d.losses[i])}
          </button>
        ))}
        {field}
        <button
          disabled={
            !(reviewable || s.phase === "discovered") ||
            !reason.trim() ||
            d.escalate ||
            !a ||
            d.losses[pick] == null
          }
          title={
            a && d.losses[pick] == null
              ? "Selected approach has no feasible legal arrival for all plausible sites"
              : undefined
          }
          onClick={() =>
            send("override", {
              action: pick,
              reason,
              value: (s.blocked as string[]).join(","),
            })
          }
        >
          Override and commit
        </button>
        {a && d.losses[pick] == null && (
          <p role="status">
            Selected approach cannot legally cover all plausible locations and
            cannot be committed.
          </p>
        )}
      </div>
    );
  return (
    <div className="inspect">
      <h2>Counterfactual lab</h2>
      <p>
        Compare a first approach with a possible incident site. Error is
        discovered on arrival.
      </p>
      <label>
        First approach
        <select value={pick} onChange={(e) => setPick(+e.target.value)}>
          {g.actions.map((a, i) => (
            <option key={i} value={i}>
              {a.unit} → {a.site} · {time(a.seconds)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Assumed true site
        <select value={target} onChange={(e) => setTarget(e.target.value)}>
          {g.candidates.map((c) => (
            <option key={c.id} value={c.id}>
              {c.id} · {c.name}
            </option>
          ))}
        </select>
      </label>
      {a && o ? (
        <>
          <article>
            <b>Total arrival · {time(o.seconds)}</b>
            <p>
              First leg {time(a.seconds)} · {(a.meters / 1000).toFixed(2)} km
            </p>
            <p>Best continuation · {o.via}</p>
            {a.site !== target && (
              <>
                <p>
                  Recovery {time(o.recovery_seconds as number | null)} ·{" "}
                  {o.turnaround
                    ? "legal turnaround in " +
                      Math.round(Number(o.turnaround_meters)) +
                      " m"
                    : "no marked turn"}
                </p>
                <p>{o.recovery.map((e) => String(e.name)).join(" → ")}</p>
                <p>
                  Backup{" "}
                  {backup
                    ? backup.unit + " · " + time(backup.seconds)
                    : "unavailable"}
                </p>
              </>
            )}
            {g.actions
              .filter((x) => x.site === target)
              .sort((a, b) => a.seconds - b.seconds)
              .slice(0, 1)
              .map((x) => (
                <div key={x.site}>
                  <p>
                    Fastest direct {time(x.seconds)} with {x.unit}
                  </p>
                  {o.seconds != null && (
                    <strong>
                      {time(o.seconds - x.seconds)} extra ·{" "}
                      {Math.round(o.meters! - x.meters)} m difference
                    </strong>
                  )}
                </div>
              ))}
          </article>
          <p>
            D follows the fastest direct path. M follows the first choice and
            then the faster available recovery. Red dashes show continuation.
            Violet shows backup from its own position.
          </p>
        </>
      ) : (
        <p>Unreachable approach</p>
      )}
    </div>
  );
}
