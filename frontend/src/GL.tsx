import { useRef, useEffect, useState } from "react";
import {
  Map as VectorMap,
  Marker,
  NavigationControl,
  LngLatBounds,
  setWorkerUrl,
  type GeoJSONSource,
} from "maplibre-gl";
import worker from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
setWorkerUrl(worker);
import "maplibre-gl/dist/maplibre-gl.css";
import type { Overlay } from "./Map";
import type { Point } from "./domain";
import { placeLabels } from "./placeLabels";
const ll = ([y, x]: Point): Point => [x, y];
export default function GL({
  data,
  zoom,
  select,
  fail,
}: {
  data: Overlay;
  zoom: number;
  select: (i: number) => void;
  fail: () => void;
}) {
  const div = useRef<HTMLDivElement>(null),
    selectRef = useRef(select),
    [map, setMap] = useState<VectorMap>();
  selectRef.current = select;
  useEffect(() => {
    let m: VectorMap;
    try {
      if (!document.createElement("canvas").getContext("webgl2")) {
        fail();
        return;
      }
      m = new VectorMap({
        container: div.current!,
        style: {
          version: 8,
          sources: {},
          layers: [
            {
              id: "bg",
              type: "background",
              paint: { "background-color": "#142331" },
            },
          ],
        },
        attributionControl: false,
      });
      m.addControl(
        new NavigationControl({ showCompass: false }),
        "bottom-right",
      );
      m.once("load", () => {
        const [[b, l], [t, r]] = data.bounds as Point[];
        m.addSource("terrain", {
          type: "image",
          url: data.image,
          coordinates: [
            [l, t],
            [r, t],
            [r, b],
            [l, b],
          ],
        });
        m.addLayer({ type: "raster", id: "terrain", source: "terrain" });
        m.addSource("routes", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
        for (const dashed of [false, true])
          m.addLayer({
            type: "line",
            id: "paths" + dashed,
            source: "routes",
            filter: ["==", "dash", dashed],
            layout: { "line-join": "round", "line-cap": "round" },
            paint: {
              "line-color": ["get", "color"],
              "line-width": ["get", "width"],
              ...(dashed ? { "line-dasharray": [2, 2] } : {}),
            },
          });
        setMap(m);
      });
      m.on("error", fail);
    } catch {
      fail();
      return;
    }
    return () => {
      m.remove();
    };
  }, []);
  useEffect(() => {
    if (map) {
      const fit = () => {
        map.resize();
        const bounds = new LngLatBounds();
        data.points.forEach((p) => bounds.extend(ll(p)));
        map.fitBounds(bounds, {
          padding: {
            top: 70,
            bottom: 85,
            left: 54,
            right: data.marks.filter((m) => m.index >= 0).length > 2 ? 148 : 88,
          },
          maxZoom: 18,
          duration: 0,
        });
      };
      const observer = new ResizeObserver(fit);
      observer.observe(div.current!);
      fit();
      return () => observer.disconnect();
    }
  }, [map, zoom]);
  useEffect(() => {
    if (!map) return;
    const ring = Array.from({ length: 81 }, (_, i): Point => [
      data.gps[0] + (Math.cos((i * Math.PI) / 40) * data.radius) / 111000,
      data.gps[1] + (Math.sin((i * Math.PI) / 40) * data.radius) / 104400,
    ]);
    map.getSource<GeoJSONSource>("routes")?.setData({
      type: "FeatureCollection",
      features: [
        ...data.lines,
        { points: ring, color: "#ffffff", width: 1.5, dash: "4" },
      ].map((l) => ({
        type: "Feature",
        properties: { color: l.color, width: l.width, dash: Boolean(l.dash) },
        geometry: { type: "LineString", coordinates: l.points.map(ll) },
      })),
    });
    const marks = data.marks.map((m) => {
      const el = document.createElement("div");
      el.className = "mapmark";
      el.innerHTML = m.html;
      el.title = m.tag;
      if (m.index >= 0) {
        el.onclick = () => selectRef.current(m.index);
        el.tabIndex = 0;
        el.onkeydown = (e) => {
          if (e.key === "Enter") selectRef.current(m.index);
        };
      }
      return new Marker({ element: el }).setLngLat(ll(m.point)).addTo(map);
    });
    let id = 0;
    const place = () => {
      cancelAnimationFrame(id);
      id = requestAnimationFrame(() => placeLabels(map.getContainer()));
    };
    map.on("moveend", place);
    map.on("resize", place);
    place();
    return () => {
      cancelAnimationFrame(id);
      map.off("moveend", place);
      map.off("resize", place);
      marks.forEach((m) => m.remove());
    };
  }, [map, data]);
  return <div ref={div} style={{ height: "100%" }} />;
}
