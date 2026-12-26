"""Shortest legal paths on (node, incoming edge) states."""

from heapq import heappop, heappush
from itertools import count
from math import dist, isfinite

import networkx as nx

from backend.app.geospatial import Projection


def duration(route):
    return sum(e["seconds"] for e in route)


def length(route):
    return sum(e["meters"] for e in route)


class Network:
    def __init__(self, graph):
        if (
            not graph["nodes"]
            or len(graph["edges"]) > 50000
            or len(graph["nodes"]) > 50000
        ):
            raise ValueError("Graph exceeds local routing limits or is empty")
        self.g = nx.MultiDiGraph()
        self.bans = {tuple(pair) for pair in graph.get("turns", [])}
        self.expansions = 0
        self.vmax = 0
        crs = Projection(next(iter(graph["nodes"].values())))
        self.xy = {key: crs.xy(p) for key, p in graph["nodes"].items()}
        self.g.add_nodes_from(self.xy)
        self.index = {}
        for edge in graph["edges"]:
            if edge.get("schedule"):
                raise ValueError("Time-dependent search unsupported")
            coords = edge["points"]
            if edge["id"] in self.index:
                raise ValueError("Duplicate edge ID")
            u, v = edge["u"], edge["v"]
            if coords[0] != graph["nodes"][u] or coords[-1] != graph["nodes"][v]:
                raise ValueError("Geometry endpoints do not match topology")
            meters = crs.line(coords).length
            speed = edge["speed"]
            if not isfinite(speed) or not 0 < speed <= 60:
                raise ValueError("Invalid speed")
            self.vmax = max(self.vmax, speed)
            data = dict(edge, meters=meters, seconds=meters / speed)
            self.index[edge["id"]] = data
            self.g.add_edge(u, v, key=edge["id"], **data)

    def route(
        self,
        origin,
        dest,
        vehicle="van",
        astar=True,
        incoming="",
        arrival=None,
        departure=None,
    ):
        """Use the Euclidean lower bound in the same projected metric as edge lengths."""
        start = (origin, incoming)
        queue = [(0, 0, 0, start)]
        costs = {start: 0.0}
        previous = {}
        tie = count(1)
        while queue:
            _, cost, _, state = heappop(queue)
            if cost > costs[state]:
                continue
            self.expansions += 1
            u, last = state
            prior = self.index[last].get("parent", last) if last else ""
            if (
                u == dest
                and (not arrival or arrival == last)
                and (not departure or (prior, departure) not in self.bans)
            ):
                path = []
                while state != start:
                    state, edge = previous[state]
                    path.append(edge)
                return path[::-1]
            for _, v, eid, edge in self.g.out_edges(u, keys=True, data=True):
                if edge.get("closed") or vehicle not in edge.get("vehicles", [vehicle]):
                    continue
                if (prior, edge.get("parent", eid)) in self.bans:
                    continue
                new = cost + edge["seconds"]
                nxt = (v, eid)
                if new >= costs.get(nxt, float("inf")):
                    continue
                costs[nxt] = new
                previous[nxt] = state, edge
                estimate = dist(self.xy[v], self.xy[dest]) / self.vmax if astar else 0
                heappush(queue, (new + estimate, new, next(tie), nxt))
        return None
