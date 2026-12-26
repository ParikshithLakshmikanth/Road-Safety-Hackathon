import { useEffect, useMemo, useState, lazy, Suspense } from "react";
import {
  MapContainer,
  Polyline,
  Circle,
  Marker,
  ImageOverlay,
  useMap,
  ZoomControl,
} from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Layers, LocateFixed, Route, TriangleAlert } from "lucide-react";
import { type Point, type Snap, colors } from "./domain";
import { terrain } from "./terrain";
import { position } from "./playback";
const GL = lazy(() => import("./GL"));
let image: string;
export type Overlay = ReturnType<typeof overlay>;
const safe = (s: string) => s.replace(/[&<>"']/g, "");
export function overlay(
  s: Snap,
  pick: number,
  compare: boolean,
  target: string,
  elapsed: number,
) {
  const g = s.scene,
    d = s.decision,
    w = d.window;
  const a = g.actions[pick],
    o = a?.outcomes[target];
  const site = (id: string) => g.candidates.findIndex((c) => c.id === id);
  const lines = g.roads.map((e) => ({
    points: e.points,
    color: e.closed ? "#ef7481" : "#637588",
    width: 5,
    dash: "",
  }));
  const marks: { point: Point; html: string; tag: string; index: number }[] =
    [];
  const add = (point: Point, html: string, tag: string, index = -1) =>
    marks.push({ point, html, tag, index });
  const path = (points: Point[], color: string, width: number, dash = "") => {
    if (points.length > 1)
      lines.push(
        { points, color: "#0c1927", width: width + 5, dash: "" },
        { points, color, width, dash },
      );
  };
  const actions = g.actions.filter(
    (r) =>
      r.unit === a?.unit && r !== a && s.phase !== "committed" && !s.result,
  );
  for (const r of [...actions, ...(a ? [a] : [])])
    path(
      r.edges.flatMap((e) => e.points),
      colors[site(r.site)],
      r === a ? 6 : 4,
      r === a ? "" : "9 6",
    );
  if (w.edges.length && w.unit === a?.unit) {
    path(
      w.edges.flatMap((e) => e.points),
      "#51e3c0",
      6,
    );
    const p = w.edges.at(-1)!.points.at(-1)!;
    add(
      p,
      '<i class="fork"></i><span class="forklabel">Decision point</span>',
      "fork",
    );
  }
  if (compare && o) {
    path(
      o.recovery.flatMap((e) => e.points),
      "#fb7e88",
      5,
      "7 6",
    );
    const backup = o.backup as { edges: typeof a.edges } | undefined;
    if (backup)
      path(
        backup.edges.flatMap((e) => e.points),
        "#b194ff",
        3,
        "4 6",
      );
    if (o.turnaround)
      add(
        o.turnaround as Point,
        '<span class="tag">↶ Legal turn</span>',
        "turn",
      );
    const direct = g.actions
      .filter((x) => x.site === target)
      .sort((x, y) => x.seconds - y.seconds)[0];
    const dpos = position(direct?.edges ?? [], elapsed);
    const wrong =
      elapsed < a.seconds
        ? position(a.edges, elapsed)
        : (position(
            o.via === "backup" && backup ? backup.edges : o.recovery,
            elapsed - a.seconds,
          ) ?? (o.discovery as Point));
    if (dpos) add(dpos, '<i class="ghost direct">D</i>', "Direct");
    if (wrong) add(wrong, '<i class="ghost mistake">M</i>', "First choice");
  }
  const [lat, lon] = g.gps;
  for (const m of g.landmarks) {
    const offset = m.point[0] > lat ? "-118px" : "92px";
    add(
      m.point,
      '<span class="poi" style="top:' +
        offset +
        '">◇ ' +
        safe(m.name) +
        "</span>",
      "landmark",
    );
  }
  add(g.gps, '<i class="gps"></i>', "GPS");
  if (g.phone)
    add(g.phone as Point, '<span class="tag">Caller</span>', "Caller");
  for (const [i, c] of g.candidates.entries()) {
    const side = c.point[0] > lat ? "upper" : "lower";
    add(
      c.point,
      '<span class="pin ' +
        side +
        '" style="--c:' +
        colors[i] +
        ";left:" +
        (i > 1 ? 118 : 19) +
        'px"><b>' +
        c.id +
        "</b>" +
        safe(c.name) +
        "</span>",
      c.name,
      i,
    );
  }
  for (const u of g.units) {
    add(
      u.point,
      '<span class="unitpin ' +
        (!u.available ? "gone" : "") +
        '"><b>✚</b>' +
        safe(u.id) +
        "</span>",
      u.id,
    );
  }
  const bounds: L.LatLngBoundsExpression = [
    [lat - 0.01385, lon - 0.01472],
    [lat + 0.01385, lon + 0.01472],
  ];
  const points = [
    g.gps,
    ...g.units.map((u) => u.point),
    ...g.candidates.map((c) => c.point),
    ...g.roads.flatMap((e) => e.points),
    ...(g.phone ? [g.phone as Point] : []),
  ];
  if (!image) image = terrain();
  return { points, bounds, lines, marks, image, radius: g.radius, gps: g.gps };
}
function Fit({ data, zoom }: { data: Overlay; zoom: number }) {
  const map = useMap();
  useEffect(() => {
    const fit = () => {
      map.invalidateSize();
      map.fitBounds(data.points, {
        paddingTopLeft: [54, 70],
        paddingBottomRight: [88, 85],
        maxZoom: 18,
        animate: false,
      });
    };
    fit();
    const ob = new ResizeObserver(fit);
    ob.observe(map.getContainer());
    return () => ob.disconnect();
  }, [map, zoom]);
  return null;
}
export default function RoadMap({
  s,
  pick,
  compare,
  target,
  select,
}: {
  s: Snap;
  pick: number;
  compare: boolean;
  target: string;
  select: (i: number) => void;
}) {
  const [gl, setGL] = useState(false),
    [zoom, setZoom] = useState(0),
    [error, setError] = useState(false);
  const [elapsed, seek] = useState(0),
    [playing, play] = useState(false);
  const duration = s.scene.actions[pick]?.outcomes[target]?.seconds ?? 0;
  const a = s.scene.actions[pick],
    actions = s.scene.actions.filter((r) => r.unit === a?.unit && r !== a);
  const site = (id: string) => s.scene.candidates.findIndex((c) => c.id === id);
  useEffect(() => {
    seek(0);
    play(false);
  }, [s, pick, compare, target]);
  useEffect(() => {
    if (playing) {
      const interval = setInterval(
        () => seek((t) => Math.min(duration, t + Math.max(1, duration / 100))),
        100,
      );
      return () => clearInterval(interval);
    }
  }, [playing, duration]);
  useEffect(() => {
    if (elapsed >= duration) play(false);
  }, [elapsed, duration]);
  const data = useMemo(
    () => overlay(s, pick, compare, target, elapsed),
    [s, pick, compare, target, elapsed],
  );
  const fail = () => {
    setError(true);
    setGL(false);
  };
  return (
    <div
      className="map"
      data-renderer={gl ? "MapLibre" : "Leaflet"}
      aria-label="Synthetic incident map"
    >
      {gl ? (
        <Suspense fallback={<p>Loading vector map…</p>}>
          <GL {...{ data, zoom, select, fail }} />
        </Suspense>
      ) : (
        <MapContainer
          center={data.gps}
          zoom={15}
          zoomSnap={0.1}
          zoomControl={false}
          minZoom={12}
          maxZoom={20}
          attributionControl={false}
        >
          <Fit data={data} zoom={zoom} />
          <ZoomControl position="bottomright" />
          <ImageOverlay url={data.image} bounds={data.bounds} opacity={0.94} />
          {data.lines.map((l, i) => (
            <Polyline
              key={i}
              positions={l.points}
              pathOptions={{
                color: l.color,
                weight: l.width,
                dashArray: l.dash,
              }}
            />
          ))}
          <Circle
            center={data.gps}
            radius={data.radius}
            pathOptions={{
              color: "#fff",
              dashArray: "4 5",
              weight: 1.5,
              fillOpacity: 0.11,
            }}
          />
          {data.marks.map((m, i) => (
            <Marker
              key={i}
              position={m.point}
              keyboard={m.index >= 0}
              title={m.tag}
              icon={L.divIcon({
                html: m.html,
                className: "mapmark",
                iconSize: [0, 0],
              })}
              eventHandlers={{ click: () => m.index >= 0 && select(m.index) }}
            />
          ))}
        </MapContainer>
      )}
      <div className="maptools">
        <button onClick={() => setGL(!gl)}>
          <Layers size={15} />
          {gl ? "MapLibre" : "Leaflet"}
        </button>
        <button aria-label="Fit routes" onClick={() => setZoom(zoom + 1)}>
          <LocateFixed size={16} />
        </button>
        {error && (
          <span>
            <TriangleAlert size={14} />
            WebGL unavailable
          </span>
        )}
      </div>
      {compare && duration > 0 ? (
        <div className="legend">
          <button
            onClick={() => {
              if (elapsed >= duration) seek(0);
              play(!playing);
            }}
          >
            {playing ? "Pause" : "Play comparison"}
          </button>
          <input
            aria-label="Comparison seconds"
            type="range"
            min={0}
            max={duration}
            value={elapsed}
            onChange={(e) => {
              play(false);
              seek(+e.target.value);
            }}
          />
          <b>{Math.floor(elapsed)}s</b>
        </div>
      ) : (
        <div className="legend">
          <span>
            <i />
            Shared path
          </span>
          <span>
            <i style={{ borderColor: colors[site(a?.site)] }} />
            Approach
          </span>
          <span>
            <i style={{ borderColor: colors[site(actions[0]?.site)] }} />
            Alternative
          </span>
        </div>
      )}
      <small className="attr">
        Synthetic roads · {gl ? "MapLibre" : "Leaflet"}
      </small>
    </div>
  );
}
