"""Simulation-only adapters. No service credentials, radios, GPS or real calls."""

from copy import deepcopy
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from backend.app.analytics.history import ApprovedCell, validate_import
from backend.app.decision import plan, posterior
from backend.app.routing import scene
from backend.app.schemas import Answer, Point
from backend.app.simulation.fixtures import load


class Input(BaseModel):
    # Ignore additive fields. Only the typed subset can enter planning.
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


class Intake(Input):
    scenario: str = Field(pattern=r"^S(0[1-9]|[1-4][0-9]|50)$")
    gps: Point
    radius_m: float = Field(gt=0, le=3000)


class FleetFix(Input):
    unit: str = Field(min_length=1, max_length=50)
    gps: Point
    age_s: float = Field(ge=0, le=15)
    available: bool


class Traffic(Input):
    edge: str = Field(min_length=1, max_length=120)
    speed_mps: float = Field(gt=0, le=60)
    closed: bool


class Caller(Input):
    question: str = Field(min_length=1, max_length=120)
    answer: Answer
    human_confirmed: Literal[True]


class Frame(Input):
    simulation: Literal[True]
    version: Literal["synthetic/1"]
    sequence: int = Field(ge=0)
    intake: Intake
    fleet: list[FleetFix] = Field(min_length=1, max_length=100)
    traffic: list[Traffic] = Field(max_length=5000)
    caller: Caller | None = None


class Source(Protocol):
    def read(self) -> dict: ...


class HistoricalSource(Protocol):
    def aggregates(self, approvals: frozenset[str]) -> tuple[ApprovedCell, ...]: ...


class DispatchSink(Protocol):
    def record(self, state: dict) -> dict: ...


class ReplaySource:
    """Substitutable recording. A missing complete frame simulates provider loss."""

    def __init__(self, frame):
        self.frame = frame

    def read(self):
        if self.frame is None:
            raise TimeoutError("Synthetic source disconnected")
        return deepcopy(self.frame)


class FixtureSource:
    def __init__(self, scenario="S01", sequence=0):
        self.scenario = scenario
        self.sequence = sequence

    def read(self):
        f = load(self.scenario)
        graph = f["graph"]
        return {
            "simulation": True,
            "version": "synthetic/1",
            "sequence": self.sequence,
            "intake": {"scenario": f["id"], "gps": f["gps"], "radius_m": f["radius"]},
            "fleet": [
                {
                    "unit": u["id"],
                    "gps": graph["nodes"][u["node"]],
                    "age_s": 0,
                    "available": u.get("available", True),
                }
                for u in graph["units"]
            ],
            "traffic": [
                {
                    "edge": e["id"],
                    "speed_mps": e["speed"],
                    "closed": e.get("closed", False),
                }
                for e in graph["edges"]
            ],
        }


class OfflineHistory:
    def __init__(self, cells: list[ApprovedCell]):
        self.cells = cells

    def aggregates(self, approvals=frozenset()):
        return validate_import(self.cells, approvals=approvals)


class SyntheticReceipt:
    def __init__(self):
        self.records = {}

    def record(self, state):
        if (
            state["phase"] != "committed"
            or not state["unit"]
            or not state["approval"]
            or state["stale"]
        ):
            raise PermissionError("Current dispatcher commitment required")
        key = state["id"], state["revision"]
        receipt = {
            "simulation": True,
            "unit": state["unit"],
            "revision": state["revision"],
        }
        if self.records.setdefault(key, receipt) != receipt:
            raise ValueError("Conflicting dispatch receipt")
        return dict(receipt)


def preview(source: Source, after=-1):
    """Experiment with a full snapshot. Unknown or stale telemetry blocks this preview."""
    frame = Frame.model_validate(source.read())
    if frame.sequence <= after:
        raise ValueError("Stale telemetry")
    f = deepcopy(load(frame.intake.scenario))
    f.update(gps=list(frame.intake.gps), radius=frame.intake.radius_m)
    graph = f["graph"]
    by_unit = {u["id"]: u for u in graph["units"]}
    by_edge = {e["id"]: e for e in graph["edges"]}
    if (
        {u.unit for u in frame.fleet} != by_unit.keys()
        or len(frame.fleet) != len(by_unit)
        or {e.edge for e in frame.traffic} != by_edge.keys()
        or len(frame.traffic) != len(by_edge)
    ):
        raise ValueError("Incomplete or mismatched fleet/traffic snapshot")
    for fix in frame.fleet:
        nodes = [n for n, p in graph["nodes"].items() if tuple(p) == fix.gps]
        if len(nodes) != 1:
            raise ValueError("Expected one unambiguous synthetic node")
        by_unit[fix.unit].update(node=nodes[0], available=fix.available)
    for record in frame.traffic:
        by_edge[record.edge].update(speed=record.speed_mps, closed=record.closed)
    data = scene(f)
    current = plan(data)
    if frame.caller:
        if frame.caller.question != current["ask"]:
            raise ValueError("Caller answered a superseded question")
        q = next(q for q in current["questions"] if q["id"] == current["ask"])
        belief = posterior(current["p"], q["likelihood"][frame.caller.answer])
        current = plan(data, belief=belief, asked=[q["id"]])
    return current
