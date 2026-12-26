"""Out-of-sample synthetic networks. Coordinates use [latitude,longitude]."""

import hashlib
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "protocol.json").read_text())


def stream(*keys):
    """Each named draw depends only on its own semantic key, never execution order."""
    return random.Random(hashlib.sha256(json.dumps(keys).encode()).digest())


def offset(center, east_m, north_m):
    lat, lon = center
    return [
        round(lat + north_m / 111195, 9),
        round(lon + east_m / (111195 * math.cos(math.radians(lat))), 9),
    ]


def corridor(layout):
    """Several braided one-way bypasses with nested directed returns and optional cross-links."""
    rng = stream("bypass", layout["seed"])
    nodes, edges, units, landmarks = {}, [], [], []
    center = layout["center"]
    n = rng.randint(2, 4)
    spacing = rng.randint(12, 56)

    def node(key, x, y):
        nodes[key] = offset(center, x, y)

    def edge(u, v, *via, **kwargs):
        eid = f"{u}>{v}"
        edges.append(
            {
                "id": eid,
                "u": u,
                "v": v,
                "name": f"Link {eid}",
                "speed": rng.randint(8, 18),
                "points": [nodes[u], *[offset(center, *p) for p in via], nodes[v]],
            }
            | kwargs
        )

    node("depot", -rng.randint(1400, 1900), -50)
    node("fork", -720, 0)
    node("west", -1040, 0)
    node("east", 980, 0)
    edge("depot", "west")
    edge("west", "fork")
    edge("east", "west", (1100, 650), (-1100, 650))
    units.append({"id": "D1", "node": "depot"})
    for i in range(n):
        key = f"G{i + 1}"
        a, b, exit_node = f"in{i}", f"out{i}", f"return{i}"
        y = (i - (n - 1) / 2) * spacing
        node(a, -270, y)
        node(b, 270, y)
        node(exit_node, rng.randint(430, 750), 2 * y)
        edge("fork", a, (-510, 2 * y))
        edge(a, b, site=key, name=f"Bypass {key}", direction="east", level=i - 1)
        edge(b, exit_node)
        edge(exit_node, "east")
        # Partially nested returns allow switching to another approach only after the exit.
        radius = rng.randint(260, 460)
        edge(exit_node, "fork", (860, -radius), (-850, -radius))
        if i and rng.random() < 0.8:
            edge(exit_node, f"in{i - 1}", (850, radius), (-370, radius))
        if rng.random() < 0.7:
            landmarks.append(
                {
                    "site": key,
                    "name": f"Arch {i + 1}",
                    "point": offset(center, 10, y + 3),
                    "quality": rng.uniform(0.65, 0.97),
                    "visible": True,
                }
            )
    units.append({"id": "D2", "node": "east"})
    if rng.random() < 0.6:
        units.append({"id": "D3", "node": "return0"})
    graph = {
        "nodes": nodes,
        "edges": edges,
        "units": units,
        "landmarks": landmarks,
        "turns": [],
    }
    return {
        "id": layout["id"],
        "gps": center,
        "sigma": 40,
        "radius": 120,
        "hold": rng.random() < 0.75,
        "graph": graph,
    }
