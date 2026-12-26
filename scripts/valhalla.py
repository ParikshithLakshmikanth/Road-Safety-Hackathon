"""Compare the same public OSM extract with two independent local routing engines."""

import argparse
import hashlib
import json
import math
import random
import statistics
import time
from pathlib import Path

import httpx
from shapely import LineString

from backend.app.geospatial import Projection
from backend.app.integrations.valhalla import RouteFailure, Valhalla
from backend.app.routing.engine import Network, duration, length

SOURCE = Path("data/road_networks/jayadev.osm")
TILES = Path(".local/valhalla")
PBF = TILES / "jayadev.osm.pbf"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    import osmium

    if SOURCE.stat().st_size > 10_000_000:
        raise ValueError("Use a bounded corridor extract")
    TILES.mkdir(exist_ok=True, parents=True)
    tmp = TILES.parent / "jayadev.build.osm.pbf"
    with osmium.SimpleWriter(str(tmp), overwrite=True) as writer:
        for item in osmium.FileProcessor(SOURCE):
            writer.add(item)
    tmp.replace(PBF)
    (TILES / "provenance.json").write_text(
        json.dumps(
            {
                "source_sha256": digest(SOURCE),
                "pbf_sha256": digest(PBF),
            }
        )
    )
    print("Converted © OpenStreetMap contributors, ODbL 1.0", SOURCE, "to", PBF)


def elapsed(start):
    return (time.perf_counter() - start) * 1000


def benchmark():
    from backend.app.geospatial.osm import read_osm

    if not PBF.exists() or json.loads((TILES / "provenance.json").read_text()) != {
        "source_sha256": digest(SOURCE),
        "pbf_sha256": digest(PBF),
    }:
        raise RuntimeError("Run prepare before starting the routing service")
    graph = read_osm(SOURCE)
    network = Network(graph)
    points = graph["nodes"]
    projection = Projection(next(iter(points.values())))
    pairs = sorted({(e["u"], e["v"]) for e in graph["edges"]})
    directed = [pair for pair in pairs if not network.g.has_edge(*pair[::-1])]
    rng = random.Random(417)
    pairs = rng.sample(directed, min(6, len(directed)))
    nodes = sorted(
        {n for pair in [(e["u"], e["v"]) for e in graph["edges"]] for n in pair}
    )
    for _ in range(8):
        pairs.append(tuple(rng.sample(nodes, 2)))
    rows = []
    with httpx.Client(trust_env=False, timeout=4) as client:
        router = Valhalla(client)
        for a, b in pairs:
            for u, v in [(a, b), (b, a)]:
                start = time.perf_counter()
                path = network.route(u, v)
                row = {
                    "from": u,
                    "to": v,
                    "networkx_ms": elapsed(start),
                    "networkx_reachable": path is not None,
                }
                if path:
                    row.update(networkx_m=length(path), networkx_s=duration(path))
                start = time.perf_counter()
                try:
                    remote = router.route(points[u], points[v])
                except RouteFailure as exc:
                    row.update(valhalla_ms=elapsed(start), failure=str(exc))
                else:
                    row.update(
                        valhalla_ms=elapsed(start),
                        valhalla_reachable=remote is not None,
                        agrees_on_access=(path is None) == (remote is None),
                    )
                    if remote:
                        row.update(
                            valhalla_m=remote["meters"], valhalla_s=remote["seconds"]
                        )
                        row["snap_max_m"] = max(
                            math.dist(
                                projection.xy(points[node]),
                                projection.xy(remote["points"][index]),
                            )
                            for node, index in [(u, 0), (v, -1)]
                        )
                        if path:
                            line = LineString(
                                [projection.xy(p) for e in path for p in e["points"]]
                            )
                            shape = LineString(
                                [projection.xy(p) for p in remote["points"]]
                            )
                            row.update(
                                hausdorff_m=line.hausdorff_distance(shape),
                                delta_m=remote["meters"] - length(path),
                            )
                rows.append(row)
    report = {
        "attribution": "© OpenStreetMap contributors, ODbL 1.0",
        "source": str(SOURCE),
        "sha256": digest(SOURCE),
        "seed": 417,
        "pairs": len(rows),
        "failures": sum("failure" in r for r in rows),
        "access_disagreements": sum(r.get("agrees_on_access") is False for r in rows),
        "networkx_median_ms": statistics.median(r["networkx_ms"] for r in rows),
        "valhalla_median_ms": statistics.median(r["valhalla_ms"] for r in rows),
    }
    print(json.dumps(report))
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/valhalla.json").write_text(
        json.dumps(dict(report, rows=rows), indent=2, allow_nan=False), encoding="utf8"
    )
    if report["failures"] or not any("hausdorff_m" in r for r in rows):
        raise SystemExit("Provider failure or no matched legal routes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "benchmark"])
    if parser.parse_args().action == "prepare":
        prepare()
    else:
        benchmark()
