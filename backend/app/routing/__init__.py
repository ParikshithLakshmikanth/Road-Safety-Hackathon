from math import dist

from backend.app.geospatial import Projection, candidates

from .engine import Network


def scene(fixture, mode="base", unavailable=()):
    from backend.app.fleet import matrix

    f = fixture
    gps = f["gps"]
    crs = Projection(gps)
    graph = f["graph"]
    radius = f["radius"]
    unsupported = False
    notes = list(f.get("notes", []))
    if mode != "base":
        change = f["updates"][mode]
        radius = change.get("radius", radius)
        unsupported = change.get("unsupported", False)
        graph = {
            **graph,
            "edges": [
                {**e, **change["edges"].get(e["id"], {})} for e in graph["edges"]
            ],
        }
        notes.append(change["note"])
    units = []
    for u in graph["units"]:
        point = graph["nodes"][u["node"]]
        units.append(
            dict(
                u,
                point=point,
                available=u["id"] not in unavailable and u.get("available", True),
                distance=dist(crs.xy(gps), crs.xy(point)),
            )
        )
    split, sites = candidates(graph, gps, radius, f["sigma"])
    net = Network(split)
    actions = [] if unsupported else matrix(net, units, sites)
    site_xy = {s["id"]: crs.xy(s["point"]) for s in sites}
    # Staging is information only. A nearby node cannot be scored as arrival.
    for c in sites:
        if not net.index[c["edge"]].get("vehicles"):
            continue
        for u in units:
            vehicle = u.get("vehicle", "van")
            if not u["available"] or vehicle in c["access"]:
                continue
            nearby = sorted(
                (dist(xy, site_xy[c["id"]]), node) for node, xy in net.xy.items()
            )
            for gap, node in nearby:
                access = net.route(u["node"], node, vehicle)
                if access is not None:
                    c.setdefault("staging", []).append(
                        {
                            "unit": u["id"],
                            "point": split["nodes"][node],
                            "gap_m": gap,
                            "node": node,
                            "edges": access,
                        }
                    )
                    c["evidence"].append(
                        f"{u['id']} can stage at {node}, {gap:.0f} m away straight-line. Last mile unknown."
                    )
                    break
    landmarks = []
    for cue in graph.get("landmarks", []):
        site = cue["site"]
        if site in site_xy:
            gap = round(dist(site_xy[site], crs.xy(cue["point"])), 2)
            landmarks.append(dict(cue, distance=gap))
    return {
        "gps": gps,
        "district": graph.get("district", "boulevard"),
        "orientation": graph.get("orientation", 0),
        "phone": f.get("phone"),
        "radius": radius,
        "roads": graph["edges"],
        "units": units,
        "landmarks": landmarks,
        "candidates": sites,
        "actions": actions,
        "notes": notes,
        "expansions": net.expansions,
        "crs": crs.crs,
    }
