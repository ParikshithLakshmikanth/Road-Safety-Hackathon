import { useState } from "react";
import { MapContainer, Polyline, Circle, Marker, Tooltip } from "react-leaflet";
import L from "leaflet";
import { api, colors, time, type T } from "./domain";
export default function Corridor() {
  const [data, show] = useState<T["Scene"]>(),
    [loading, setLoading] = useState(false),
    [error, report] = useState(false),
    [idx, pick] = useState(0);
  async function load() {
    setLoading(true);
    report(false);
    try {
      show(await api<T["Scene"]>("corridor", undefined, undefined, 0));
    } catch {
      report(true);
    } finally {
      setLoading(false);
    }
  }
  const a = data?.actions[idx];
  return (
    <div className="corridor">
      <button
        disabled={loading}
        onClick={() => (data ? show(undefined) : load())}
      >
        {loading
          ? "Importing local OSM…"
          : data
            ? "Close road inspection"
            : "Inspect real OSM crossing"}
      </button>
      {error && (
        <span role="alert">
          Corridor unavailable. Synthetic cases remain available.
        </span>
      )}
      {data && a && (
        <div className="corridorView">
          <div>
            <h2>Jayadev Vihar · offline OSM</h2>
            <p>
              Two selected approaches at a grade-separated crossing with no
              shared vertex. Units and travel times are synthetic. Turn relation
              coverage is incomplete.
            </p>
            {data.actions.map((r, i) => (
              <button
                className={idx === i ? "active" : ""}
                key={i}
                onClick={() => pick(i)}
              >
                {r.unit} → {data.candidates.find((c) => c.id === r.site)?.name}{" "}
                · {time(r.seconds)}
              </button>
            ))}
            <p>
              ©{" "}
              <a
                href="https://www.openstreetmap.org/copyright"
                target="_blank"
                rel="noreferrer"
              >
                OpenStreetMap contributors
              </a>{" "}
              · ODbL 1.0
            </p>
          </div>
          <MapContainer
            center={data.gps}
            zoom={16}
            preferCanvas
            attributionControl={false}
          >
            <Polyline
              positions={data.roads.map((e) => e.points)}
              pathOptions={{ weight: 3, color: "#455768" }}
            />
            <Polyline
              positions={a.edges.flatMap((e) => e.points)}
              pathOptions={{ weight: 6, color: colors[a.site === "A" ? 0 : 1] }}
            />
            <Circle
              center={data.gps}
              radius={data.radius}
              pathOptions={{ color: "#ffce71" }}
            />
            {data.units.map((u) => (
              <Marker
                key={u.id}
                position={u.point}
                icon={L.divIcon({
                  className: "mapmark",
                  html: '<span class="unitpin">✚</span>',
                })}
              >
                <Tooltip permanent>{u.id}</Tooltip>
              </Marker>
            ))}
          </MapContainer>
        </div>
      )}
    </div>
  );
}
