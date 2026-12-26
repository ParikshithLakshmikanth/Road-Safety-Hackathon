"""F01, F02, F03, I01, I05 and I06 regression and independent routing checks."""

import itertools
import math
import xml.etree.ElementTree as ET

import networkx as nx
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.geospatial import Projection, candidates
from backend.app.geospatial.osm import parse, real_scene, restrictions, validate
from backend.app.routing import scene
from backend.app.routing.engine import Network, duration, length
from backend.app.schemas import Scene
from backend.app.simulation import create, project
from backend.app.simulation.fixtures import cases, load, old_graphs


def test_F07_distinct_geometry():
    """Compare the routed polylines after removing translation and sub-metre noise."""
    networks, paths, districts = set(), set(), set()
    for f in cases():
        sid = f["id"]
        assert load(sid)["checksum"] == f["checksum"]
        crs = Projection(f["gps"])
        origin = crs.xy(f["gps"])

        def shape(edge, crs=crs, origin=origin):
            return tuple(
                tuple(round(x - y) for x, y in zip(crs.xy(p), origin))
                for p in edge["points"]
            )

        graph = f["graph"]
        districts.add(graph["district"])
        networks.add(tuple(sorted(map(shape, graph["edges"]))))
        state = create("test", sid, "geometry")
        view = project(state)
        route = view["scene"]["actions"][view["decision"]["best"]]
        paths.add(tuple(p for e in route["edges"] for p in shape(e)))
        old = old_graphs()[sid]
        assert state["graph"] != old["checksum"]
        state["graph"] = old["checksum"]
        historic = project(state)
        assert historic["graph"] == old["checksum"]
        assert historic["scene"]["actions"] == scene(old, "base", ())["actions"]
    assert len(networks) == len(paths) == 50
    assert len(districts) >= 19


def test_F01_coordinate_order_projection_split():
    f = load("S01")
    crs = Projection(f["gps"])
    assert crs.crs == 32645
    assert crs.point(crs.xy(f["gps"])) == pytest.approx(f["gps"])
    with pytest.raises(ValueError):
        Projection(f["gps"][::-1])
    split, sites = candidates(f["graph"], f["gps"], 15, 35)
    assert [c["distance"] for c in sites] == pytest.approx([14, 14], abs=0.001)
    assert sites[0]["prior"] == pytest.approx(0.56 * math.exp(-0.08), abs=1e-5)
    net = Network(split)
    for candidate in sites:
        e = candidate["edge"]
        pair = [net.index[e], net.index[e + ":tail"]]
        assert length(pair) == pytest.approx(260, abs=0.001)
        assert pair[0]["points"][-1] == pair[1]["points"][0] == candidate["point"]
    assert not candidates(f["graph"], f["gps"], 13, 35)[1]


@pytest.mark.parametrize("value", [-1, 0, float("inf"), float("nan"), 5001])
def test_invalid_radius(value):
    f = load("S08")
    with pytest.raises(ValueError):
        candidates(f["graph"], f["gps"], value, 35)


def test_F01_non_noded_crossing():
    x = scene(load("S08"))
    a, b = x["candidates"]
    assert b["level"] is None
    assert b["quality"] < a["quality"]
    assert a["node"] != b["node"]
    assert [e["id"] for e in x["actions"][0]["outcomes"]["B"]["recovery"]][:2] == [
        "roadA:tail",
        "returnA",
    ]


def test_F02_recovery_at_discovery():
    x = scene(load("S06"))
    primary = next(
        a for a in x["actions"] if a["unit"] == "MED-02" and a["site"] == "A"
    )
    cell = primary["outcomes"]["B"]
    assert cell["via"] == "backup"
    assert cell["backup"]["seconds"] < cell["recovery_seconds"]
    assert cell["seconds"] == pytest.approx(
        primary["seconds"] + cell["backup"]["seconds"]
    )
    assert cell["meters"] == pytest.approx(
        primary["meters"] + length(cell["backup"]["edges"])
    )
    assert cell["discovery"] == primary["edges"][-1]["points"][-1]
    assert primary["seconds"] < x["actions"][0]["seconds"]
    assert x["units"][0]["distance"] < x["units"][1]["distance"]
    only = scene(load("S06"), unavailable=["MED-01"])
    assert only["actions"][0]["outcomes"]["B"]["via"] == "continue"


def test_I01_hand_cost_matrix():
    # Independent rounded UTM geometry worksheet in docs/ROADS.md.
    x = scene(load("S22"))
    rows = [[a["outcomes"][i]["seconds"] for i in "AB"] for a in x["actions"]]
    expected = [[83.147, 526.88], [207.02, 83.147], [443.73, 526.88], [526.88, 443.73]]
    for row, ref in zip(rows, expected):
        assert row == pytest.approx(ref, abs=0.02)
    risks = [a * 0.62 + b * 0.38 for a, b in rows]
    assert risks.index(min(risks)) == 1


def test_I06_serial_checkpoints():
    a, b = scene(load("S21"))["actions"][:2]
    assert a["outcomes"]["B"]["seconds"] == pytest.approx(b["seconds"])
    assert [e["id"] for e in a["outcomes"]["B"]["recovery"]] == ["middle"]


def test_I06_median_opening_geometry_and_staging():
    recovery = scene(load("S02"))["actions"][0]["outcomes"]["B"]
    assert recovery["turnaround_meters"] == pytest.approx(
        850 + math.hypot(16, 14), abs=0.01
    )
    assert recovery["turnaround_seconds"] == pytest.approx(
        recovery["turnaround_meters"] / 12
    )
    stage = scene(load("S29"))["candidates"][1]["staging"][0]
    assert stage["unit"] == "MED-01" and stage["gap_m"] == pytest.approx(28, abs=0.01)


def test_F03_turn_restriction_parallel_disconnected_and_blocked():
    f = load("S11")
    g = f["graph"]
    g["nodes"]["island"] = f["gps"]
    net = Network(g)
    assert net.route("depot", "island") is None
    assert net.route("split", "inB")[0]["id"] == "forbidden"
    assert net.route("split", "inB", incoming="trunk")[0]["id"] == "enterB"
    assert net.g.number_of_edges("split", "inB") == 2
    assert net.route("split", "depot") is None
    with pytest.raises(ValueError):
        g["edges"][0]["schedule"] = {"after": 10}
        Network(g)
    flood = scene(load("S28"), "isolated")
    assert not flood["actions"] and len(flood["candidates"]) == 2


def test_F03_post_split_restriction_and_vehicle():
    f = load("S01")
    f["graph"]["turns"] = [["roadA", "returnA"]]
    x = scene(f, unavailable=["MED-02"])
    wrong = x["actions"][0]["outcomes"]["B"]
    assert (
        wrong["via"] == "unreachable"
        and wrong["seconds"] is None
        and wrong["meters"] is None
    )
    f = load("S29")
    x = scene(f)
    assert len(x["actions"]) == 3 and {
        a["unit"] for a in x["actions"] if a["site"] == "B"
    } == {"MED-02"}


def bellman_ford(graph, origin, dest, vehicle):
    """Independent line-graph construction with explicit super-source and terminal."""
    line = nx.DiGraph()
    line.add_nodes_from(["start", "end"])
    crs = Projection(next(iter(graph["nodes"].values())))
    allowed = [
        e
        for e in graph["edges"]
        if not e.get("closed") and vehicle in e.get("vehicles", [vehicle])
    ]
    for e in allowed:
        points = list(map(crs.xy, e["points"]))
        weight = (
            sum(math.dist(x, y) for x, y in itertools.pairwise(points)) / e["speed"]
        )
        if origin == e["u"]:
            line.add_edge("start", e["id"], weight=weight)
        if dest == e["v"]:
            line.add_edge(e["id"], "end", weight=0)
        for p in allowed:
            if p["v"] == e["u"] and [p["id"], e["id"]] not in graph["turns"]:
                line.add_edge(p["id"], e["id"], weight=weight)
    if origin == dest:
        return 0.0
    try:
        return nx.bellman_ford_path_length(line, "start", "end", weight="weight")
    except nx.NetworkXNoPath:
        return None


@given(
    case=st.integers(1, 50),
    unit=st.integers(0, 1),
    index=st.integers(0, 100),
    speed=st.integers(2, 25),
)
@settings(max_examples=100, deadline=None, derandomize=True)
def test_F03_astar_dijkstra_independent_reference(case, unit, index, speed):
    graph = load(f"S{case:02}")["graph"]
    graph["edges"][0]["speed"] = speed
    vehicle = graph["units"][unit]["vehicle"]
    origin = graph["units"][unit]["node"]
    dest = list(graph["nodes"])[index % len(graph["nodes"])]
    expected = bellman_ford(graph, origin, dest, vehicle)
    net = Network(graph)
    for astar in [True, False]:
        path = net.route(origin, dest, vehicle, astar)
        if expected is None:
            assert path is None
        else:
            assert duration(path) == pytest.approx(expected, abs=1e-7)


def test_F01_real_corridor_and_navigable_scene():
    audit = validate()
    assert (
        audit["sha256"]
        == "6afa754e3ada9df0fad9fb93b808b47f7a97b1de0279f6c5e8f4a2e92cd4e251"
    )
    assert audit["gps"] == pytest.approx([20.295234571, 85.824812901], abs=1e-6)
    assert audit["relations"] == 0
    assert {"Jaydev Vihar Flyover", "Bidyut Marg"} <= {
        c["name"] for c in audit["nearby"] if c["offset_m"] == 0
    }
    x = Scene.model_validate(real_scene())
    assert len(x.actions) >= 2 and len(x.candidates) == 2
    assert {(m.site, m.visible) for m in x.landmarks} == {("A", True), ("B", False)}
    assert "OpenStreetMap" in x.notes[0]


@pytest.mark.parametrize(
    ("rule", "blocked"), [("no_left_turn", "B"), ("only_left_turn", "C")]
)
def test_F03_relation_audit(rule, blocked):
    xml = ET.fromstring(f"""<osm><relation id="99">
      <member type="way" ref="1" role="from"/><member type="way" ref="2" role="to"/>
      <member type="node" ref="a" role="via"/>
      <tag k="type" v="restriction"/><tag k="restriction" v="{rule}"/></relation>
      <relation id="100"><tag k="type" v="restriction"/><tag k="restriction:conditional" v="..."/></relation>
      </osm>""")
    edges = [
        {"id": "A", "road": "1", "u": "p", "v": "a"},
        {"id": "B", "road": "2", "u": "a", "v": "s"},
        {"id": "C", "road": "3", "u": "a", "v": "t"},
    ]
    bans, report = restrictions(xml, edges)
    assert bans == [("A", blocked)] and report["unsupported"][0]["relation"] == "100"
    with pytest.raises(ValueError):
        parse(b"<!DOCTYPE osm><osm/>")
