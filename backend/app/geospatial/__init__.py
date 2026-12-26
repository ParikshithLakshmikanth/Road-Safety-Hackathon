"""Map boundary is lat,lon (EPSG:4326). Internally use metres in local UTM."""

import math
from functools import lru_cache

from pyproj import Transformer
from shapely import LineString, Point, STRtree
from shapely.ops import substring


@lru_cache(maxsize=8)
def transforms(zone):
    return (
        Transformer.from_crs(4326, zone, always_xy=True),
        Transformer.from_crs(zone, 4326, always_xy=True),
    )


class Projection:
    def __init__(self, center):
        lat, lon = center
        if not -80 <= lat <= 84 or not -180 <= lon < 180:
            raise ValueError("Invalid UTM center")
        self.crs = (32601 if lat >= 0 else 32701) + int((lon + 180) // 6)
        self.forward, self.inverse = transforms(self.crs)

    def xy(self, latlon):
        lat, lon = latlon
        if not -80 <= lat <= 84 or not -180 <= lon < 180:
            raise ValueError("Invalid latitude or longitude")
        return self.forward.transform(lon, lat, errcheck=True)

    def point(self, xy):
        lon, lat = self.inverse.transform(*xy, errcheck=True)
        return [round(lat, 9), round(lon, 9)]

    def line(self, coords):
        line = LineString(map(self.xy, coords))
        if not line.is_valid or not math.isfinite(line.length) or line.length <= 0:
            raise ValueError("Invalid road geometry")
        return line


def candidates(graph, gps, radius, sigma):
    """Split directed arcs at the perpendicular foot. Keep turn identity across splits."""
    if not (0 < radius <= 5000 and 0 < sigma <= 5000):
        raise ValueError("Expected positive finite metre bounds")
    crs = Projection(gps)
    point = Point(crs.xy(gps))
    if len(graph["edges"]) > 50000:
        raise ValueError("Oversized candidate graph")
    arcs = [e for e in graph["edges"] if e.get("site") and not e.get("closed")]
    if len(arcs) != len({e["site"] for e in arcs}):
        raise ValueError("Each stopping site must identify one directed edge")
    lines = [crs.line(e["points"]) for e in arcs]
    found = STRtree(lines).query(point, predicate="dwithin", distance=radius)
    result = []
    updates = {}
    graph = {**graph, "nodes": dict(graph["nodes"])}
    for index in found:
        e, line = arcs[index], lines[index]
        site = e["site"]
        along = line.project(point)
        foot = line.interpolate(along)
        gap = point.distance(foot)
        location = crs.point(foot.coords[0])
        node = f"site:{site}"
        if along < 1e-3:
            node = e["u"]
            location = e["points"][0]
        elif along >= line.length - 1e-3:
            node = e["v"]
            location = e["points"][-1]
        else:
            graph["nodes"][node] = location
            pieces = [substring(line, 0, along), substring(line, along, line.length)]
            head, tail = [[crs.point(p) for p in part.coords] for part in pieces]
            head[0], tail[-1] = e["points"][0], e["points"][-1]
            updates[e["id"]] = [
                dict(e, v=node, points=head),
                dict(e, u=node, points=tail, id=e["id"] + ":tail", parent=e["id"]),
            ]
        quality = e.get("quality", 1 if e.get("level") is not None else 0.75)
        weight = e.get("weight", 1)
        if not (0 <= quality <= 1 and math.isfinite(weight) and weight > 0):
            raise ValueError("Invalid prior or quality")
        result.append(
            {
                "id": site,
                "name": e["name"],
                "point": location,
                "node": node,
                "edge": e["id"],
                "road": e.get("road", e["id"]),
                "level": e.get("level"),
                "distance": round(gap, 3),
                "direction": e.get("direction", "unknown"),
                "quality": quality,
                "access": e.get("vehicles", ["van", "4x4"]),
                "prior": weight * math.exp(max(-80, -0.5 * (gap / sigma) ** 2)),
                "evidence": [
                    f"GPS offset {gap:.1f} m",
                    f"Scenario weight {weight:g}",
                    "Level unknown"
                    if e.get("level") is None
                    else f"Level {e['level']}",
                ],
                "uncertainty": sigma,
                "last_m": e.get("last_m", 0),
            }
        )
    graph["edges"] = [
        segment for e in graph["edges"] for segment in updates.get(e["id"], [e])
    ]
    return graph, sorted(result, key=lambda c: c["id"])
