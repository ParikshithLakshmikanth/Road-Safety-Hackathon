"""Local corridor verification. Never downloads data unless explicitly requested."""

import argparse
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from backend.app.geospatial import Projection, candidates
from backend.app.routing import scene

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "data/road_networks/jayadev.osm"
ATTRIBUTION = (
    "© OpenStreetMap contributors · ODbL 1.0 · https://www.openstreetmap.org/copyright"
)
QUERY = (
    '[out:xml][timeout:20];way["highway"](20.291,85.815,20.306,85.831)->.roads;'
    '(.roads;rel(bw.roads)["type"="restriction"];);(._;>;);out body;'
)
SOURCE = "https://overpass-api.de/api/interpreter"
MAX_BYTES = 6 * 1024**2


def download(path):
    import requests

    if path.exists():
        raise FileExistsError(
            "Choose a new local file. Existing extracts are immutable."
        )
    with requests.get(
        SOURCE,
        params={"data": QUERY},
        timeout=(5, 40),
        stream=True,
        headers={"User-Agent": "OneQuestion/1.0 (local educational corridor study)"},
    ) as r:
        r.raise_for_status()
        content = bytearray()
        for chunk in r.iter_content(64000):
            content.extend(chunk)
            if len(content) > MAX_BYTES:
                raise ValueError("Extract too large")
    root = parse(bytes(content))
    if root.find("remark") is not None or root.find("way") is None:
        raise ValueError("No complete road data")
    with path.open("xb") as out:
        out.write(content)


def parse(content):
    if b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
        raise ValueError("Unsupported XML declaration")
    root = ET.fromstring(content)
    if (
        root.tag != "osm"
        or len(root.findall("node")) > 50000
        or len(root.findall("way")) > 10000
    ):
        raise ValueError("Invalid or oversized OSM graph")
    return root


def tags(item):
    return {t.get("k"): t.get("v") for t in item.findall("tag")}


def restrictions(xml, edges):
    """Translate unqualified via-node no_* / only_* to forbidden edge pairs."""
    incoming = defaultdict(list)
    outgoing = defaultdict(list)
    for e in edges:
        incoming[e["v"]].append(e)
        outgoing[e["u"]].append(e)
    bans = set()
    unsupported = []
    n = 0
    for rel in xml.findall("relation"):
        t = tags(rel)
        if not t.get("type", "").startswith("restriction"):
            continue
        n += 1
        members = rel.findall("member")
        by_role = {m.get("role"): (m.get("type"), m.get("ref")) for m in members}
        rule = t.get("restriction", "")

        def reject(reason, relation=rel):
            unsupported.append({"relation": relation.get("id"), "reason": reason})

        if (
            len(members) != 3
            or any(
                by_role.get(k, ("",))[0] != v
                for k, v in [("from", "way"), ("via", "node"), ("to", "way")]
            )
            or not rule.startswith(("no_", "only_"))
            or "except" in t
            or any(k.startswith("restriction:") for k in t)
        ):
            reject("Unsupported via, exception or conditional semantics")
            continue
        via = by_role["via"][1]
        src = by_role["from"][1]
        dst = by_role["to"][1]
        before = [e for e in incoming[via] if e["road"] == src]
        after = [e for e in outgoing[via] if e["road"] == dst]
        if not before or not after:
            reject("Missing eligible connected ways")
            continue
        if len(after) > 1 and rule not in ("no_u_turn", "only_u_turn"):
            reject("Ambiguous outgoing way")
            continue
        for a in before:
            for b in outgoing[via]:
                match = b in after and (not rule.endswith("u_turn") or b["v"] == a["u"])
                if match == rule.startswith("no_"):
                    bans.add((a["id"], b["id"]))
    return sorted(bans), {
        "relations": n,
        "unsupported": unsupported,
        "forbidden_pairs": len(bans),
    }


def read_osm(path):
    """Import all connected and disconnected components without geometric noding."""
    import osmnx as ox

    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Oversized extract")
    content = path.read_bytes()
    xml = parse(content)
    attrs = {w.get("id"): tags(w) for w in xml.findall("way")}
    raw = ox.graph_from_xml(path, simplify=False, retain_all=True)
    nodes = {str(k): [v["y"], v["x"]] for k, v in raw.nodes(data=True)}
    edges = []
    skipped = Counter()
    for u, v, k, rec in raw.edges(keys=True, data=True):
        way = str(rec["osmid"])
        t = attrs[way]
        kind = t.get("highway")
        access = next(
            (t[key] for key in ("motor_vehicle", "vehicle", "access") if key in t), None
        )
        if kind not in {
            "motorway",
            "trunk",
            "primary",
            "secondary",
            "tertiary",
            "residential",
            "unclassified",
            "service",
            "living_street",
            "motorway_link",
            "trunk_link",
            "primary_link",
            "secondary_link",
            "tertiary_link",
            "track",
            "road",
        }:
            skipped["road_class"] += 1
            continue
        if access in {
            "no",
            "private",
            "agricultural",
            "forestry",
            "customers",
            "delivery",
        }:
            skipped["access"] += 1
            continue
        if rec["length"] <= 0:
            skipped["degenerate"] += 1
            continue
        if any("conditional" in key for key in t) or t.get("oneway") in {
            "reversible",
            "alternating",
        }:
            skipped["conditional"] += 1
            continue
        limit = t.get("maxspeed", "")
        speed = (
            min(16, float(limit) / 3.6) if re.fullmatch(r"[1-9]\d{0,2}", limit) else 10
        )
        layer = t.get("layer", "")
        a, b = nodes[str(u)], nodes[str(v)]
        heading = math.atan2(b[0] - a[0], (b[1] - a[1]) * math.cos(math.radians(a[0])))
        direction = ["east", "north", "west", "south"][round(heading * 2 / math.pi) % 4]
        edges.append(
            {
                "id": f"{way}/{u}/{v}/{k}",
                "u": str(u),
                "v": str(v),
                "points": [a, b],
                "speed": speed,
                "road": way,
                "name": t.get("name", t.get("ref", f"{kind} {way}")),
                "level": int(layer) if re.fullmatch(r"-?\d+", layer) else None,
                "direction": direction,
                "bridge": t.get("bridge"),
                "tunnel": t.get("tunnel"),
                "access": access,
                "oneway": t.get("oneway"),
                "class": kind,
                "tags": t,
            }
        )
    bans, audit = restrictions(xml, edges)
    audit.update(
        skipped=dict(skipped),
        nodes=len(nodes),
        directed_edges=len(edges),
        osm_base=xml.find("meta").get("osm_base")
        if xml.find("meta") is not None
        else None,
        sha256=hashlib.sha256(content).hexdigest(),
        importer="oq.osm.1",
        attribution=ATTRIBUTION,
    )
    return {"nodes": nodes, "edges": edges, "turns": bans, "audit": audit}


def crossing(graph):
    """Use a projected spatial join, requiring intersecting interiors and no shared node."""
    import geopandas as gpd
    from shapely import LineString

    gdf = gpd.GeoDataFrame(
        [
            {
                "edge": i,
                "bridge": e["bridge"] == "yes",
                "way": e["name"],
                "road": e["class"],
                "geometry": LineString([(x, y) for y, x in e["points"]]),
            }
            for i, e in enumerate(graph["edges"])
        ],
        crs=4326,
    ).to_crs(32645)
    decks = gdf[gdf.bridge & gdf.way.eq("Jaydev Vihar Flyover")]
    lower = gdf[
        ~gdf.bridge
        & gdf.road.isin(["primary", "secondary", "tertiary", "trunk", "trunk_link"])
    ]
    pairs = gpd.sjoin(decks, lower, predicate="crosses")
    for _, row in pairs.iterrows():
        a, b = graph["edges"][row.edge_left], graph["edges"][row.edge_right]
        if {a["u"], a["v"]}.isdisjoint({b["u"], b["v"]}):
            point = row.geometry.intersection(lower.loc[row.index_right].geometry)
            return Projection([20.3, 85.82]).point(point.coords[0]), a["id"], b["id"]
    raise ValueError("No qualifying non-noded crossing")


def shortlist(graph, gps, radius=35):
    """One nearest directed arc per way and heading within radius."""
    indexed = dict(graph, edges=[dict(e, site=e["id"]) for e in graph["edges"]])
    _, sites = candidates(indexed, gps, radius, radius * 0.65)
    seen = set()
    for c in sorted(sites, key=lambda x: x["distance"]):
        key = (c["road"], c["direction"])
        if key in seen:
            continue
        seen.add(key)
        yield c


def join_landmarks(graph):
    """Attach training landmarks to nearby candidate arcs. Visibility remains exogenous."""
    import geopandas as gpd
    from shapely import LineString

    features = json.loads(
        (ROOT / "data/landmarks/crossing.geojson").read_text(encoding="utf8")
    )
    cues = gpd.GeoDataFrame.from_features(features, crs=4326).to_crs(32645)
    sites = gpd.GeoDataFrame(
        [
            {
                "site": e["site"],
                "geometry": LineString([(x, y) for y, x in e["points"]]),
            }
            for e in graph["edges"]
            if e.get("site")
        ],
        crs=4326,
    ).to_crs(32645)
    matched = gpd.sjoin_nearest(
        cues, sites, max_distance=10, distance_col="offset"
    ).to_crs(4326)
    return [
        {
            "point": [row.geometry.y, row.geometry.x],
            "name": row["name"],
            "site": row.site,
            "visible": bool(row.visible),
            "quality": float(row.quality),
            "offset": float(row.offset),
        }
        for _, row in matched.iterrows()
    ]


def validate(path=SAMPLE):
    graph = read_osm(path)
    gps, deck, other = crossing(graph)
    sites = list(shortlist(graph, gps))
    if not {deck, other}.issubset({c["edge"] for c in sites}):
        raise ValueError("Geometric ambiguity did not survive projection")
    return {
        **graph["audit"],
        "gps": gps,
        "deck": deck,
        "crossing": other,
        "nearby": [
            {
                "edge": c["edge"],
                "name": c["name"],
                "level": c["level"],
                "offset_m": c["distance"],
            }
            for c in sites
        ],
    }


@lru_cache(maxsize=1)
def real_scene():
    graph = read_osm(SAMPLE)
    gps, deck, other = crossing(graph)
    selected = {deck: "A", other: "B"}
    incoming = defaultdict(list)
    for edge in graph["edges"]:
        incoming[edge["v"]].append(edge)
        if edge["id"] in selected:
            edge["site"] = selected[edge["id"]]
    graph["landmarks"] = join_landmarks(graph)
    graph["units"] = []
    for edge in graph["edges"]:
        if "site" not in edge:
            continue
        start = edge
        for _ in range(4):
            prev = [e for e in incoming[start["u"]] if e["u"] != start["v"]]
            if not prev:
                break
            start = next((e for e in prev if e["road"] == start["road"]), prev[0])
        graph["units"].append(
            {"id": "SIM-" + edge["site"], "node": start["u"], "vehicle": "van"}
        )
    result = scene(
        {
            "graph": graph,
            "gps": gps,
            "radius": 35,
            "sigma": 20,
            "notes": [
                ATTRIBUTION,
                "Read-only synthetic exercise at a mapped crossing. Two illustrative arcs, not exhaustive.",
            ],
        }
    )
    crs = Projection(gps)
    center = crs.xy(gps)
    result["roads"] = [
        {k: e[k] for k in ("id", "name", "points", "level", "class")}
        for e in result["roads"]
        if any(math.dist(crs.xy(p), center) < 650 for p in e["points"])
    ]
    result["audit"] = graph["audit"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download", type=Path, help="Explicitly request a new immutable extract"
    )
    parser.add_argument("--file", type=Path, default=SAMPLE)
    args = parser.parse_args()
    if args.download:
        download(args.download)
    print(
        json.dumps(validate(args.download or args.file), ensure_ascii=False, indent=2)
    )
