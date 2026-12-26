"""Direct travel and independent backup from the instant of discovery."""

from itertools import pairwise
from math import dist

from backend.app.geospatial import Projection
from backend.app.routing.engine import duration, length


def first_turn(route):
    """Locate the far end of a designated turning arc along its incoming heading."""
    meters = 0.0
    seconds = 0.0
    for i, edge in enumerate(route):
        if not edge.get("turnaround"):
            meters += edge["meters"]
            seconds += edge["seconds"]
            continue
        points = edge["points"]
        proj = Projection(points[0])
        vertices = list(map(proj.xy, points))
        a, b = map(proj.xy, route[i - 1]["points"][-2:]) if i else vertices[:2]
        dx, dy = b[0] - a[0], b[1] - a[1]
        j = max(
            range(len(vertices)),
            key=lambda j: vertices[j][0] * dx + vertices[j][1] * dy,
        )
        partial = sum(dist(p, q) for p, q in pairwise(vertices[: j + 1]))
        return points[j], meters + partial, seconds + partial / edge["speed"]
    return None, None, None


def matrix(net, units, sites):
    direct = {}
    actions = []

    def to(origin, c, unit, incoming=""):
        edge = net.index[c["edge"]]
        arrival = c["edge"] if edge["v"] == c["node"] else None
        departure = c["edge"] if edge["u"] == c["node"] else None
        vehicle = unit.get("vehicle", "van")
        if vehicle not in edge.get("vehicles", [vehicle]):
            return None
        return net.route(
            origin,
            c["node"],
            vehicle,
            incoming=incoming,
            arrival=arrival,
            departure=departure,
        )

    for unit in units:
        if unit["available"]:
            for c in sites:
                route = to(unit["node"], c, unit)
                if route is not None:
                    direct[unit["id"], c["id"]] = route

    for unit in units:
        uid = unit["id"]
        for c in sites:
            sid = c["id"]
            path = direct.get((uid, sid))
            if path is None:
                continue
            costs = {}
            for target in sites:
                tid = target["id"]
                if sid == tid:
                    costs[tid] = {
                        "seconds": duration(path),
                        "meters": length(path),
                        "recovery": [],
                        "via": "direct",
                    }
                    continue
                recovery = to(c["node"], target, unit, path[-1]["id"] if path else "")
                backup = min(
                    (
                        (duration(p), other, p)
                        for (other, site), p in direct.items()
                        if site == tid and other != uid
                    ),
                    default=None,
                )
                use_backup = backup is not None and (
                    recovery is None or backup[0] < duration(recovery)
                )
                continuation = backup[2] if use_backup else recovery
                turn, turn_meters, turn_seconds = first_turn(recovery or [])
                costs[tid] = {
                    "discovery": c["point"],
                    "elapsed": duration(path),
                    "seconds": duration(path) + duration(continuation)
                    if continuation is not None
                    else None,
                    "meters": length(path) + length(continuation)
                    if continuation is not None
                    else None,
                    "recovery": recovery or [],
                    "recovery_seconds": duration(recovery)
                    if recovery is not None
                    else None,
                    "turnaround": turn,
                    "turnaround_meters": turn_meters,
                    "turnaround_seconds": turn_seconds,
                    "backup": {
                        "unit": backup[1],
                        "seconds": backup[0],
                        "edges": backup[2],
                    }
                    if backup
                    else None,
                    "via": "unreachable"
                    if continuation is None
                    else "backup"
                    if use_backup
                    else "continue",
                }
            actions.append(
                {
                    "unit": uid,
                    "site": sid,
                    "edges": path,
                    "meters": length(path),
                    "seconds": duration(path),
                    "outcomes": costs,
                }
            )
    return actions
