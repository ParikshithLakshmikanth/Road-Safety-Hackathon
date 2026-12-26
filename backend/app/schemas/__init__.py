from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language = Literal["en", "hi", "kn", "or"]
Answer = Literal["yes", "no", "unsure", "unavailable", "left", "blind", "conflict"]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Point = tuple[
    Annotated[float, Field(ge=-90, le=90)], Annotated[float, Field(ge=-180, le=180)]
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Start(Strict):
    scenario: str = Field(pattern=r"^S(0[1-9]|[1-4][0-9]|50)$")
    scope: str = Field(min_length=16, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class Command(Strict):
    v: Literal[1] = 1
    revision: int = Field(ge=0)
    key: str = Field(min_length=8, max_length=80)
    kind: Literal[
        "answer",
        "approve",
        "share",
        "tick",
        "escalate",
        "reset",
        "change",
        "language",
        "report",
        "override",
        "withdraw",
        "stale",
        "recover",
        "review",
        "script",
        "depth",
    ]
    language: Language | None = None
    answer: Answer | None = None
    question: str | None = Field(None, max_length=120)
    reason: str = Field("", max_length=150)
    action: int | None = Field(None, ge=0, le=100)
    seconds: float = Field(default=1, gt=0, le=600)
    branch: Literal["script", "alt"] = "script"
    source: str = Field("witness-1", max_length=50)
    value: str = Field("", max_length=60)

    @model_validator(mode="after")
    def required(self):
        if self.kind == "answer" and not (self.answer and self.question):
            raise ValueError("Question and answer required")
        if self.kind == "language" and not self.language:
            raise ValueError("Language required")
        if self.kind in ("override", "review") and not self.reason.strip():
            raise ValueError("Record a reason")
        return self


class Model(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)


class Edge(Model):
    id: str
    points: list[Point] = Field(min_length=2)


class Segment(Edge):
    meters: Nonnegative
    seconds: Nonnegative


class Candidate(Model):
    id: str
    point: Point
    name: str
    distance: Nonnegative
    level: int | None
    direction: str
    evidence: list[str]
    quality: Probability
    access: list[str]
    edge: str


class Outcome(Model):
    seconds: Nonnegative | None
    meters: Nonnegative | None
    recovery: list[Segment]
    via: str


class Action(Model):
    unit: str
    site: str
    seconds: Nonnegative
    meters: Nonnegative
    edges: list[Segment]
    outcomes: dict[str, Outcome]


class Unit(Model):
    id: str
    point: Point
    available: bool
    distance: Nonnegative
    vehicle: str


class Landmark(Model):
    point: Point
    name: str
    site: str
    visible: bool


class Scene(Model):
    gps: Point
    district: str = "boulevard"
    orientation: float = 0
    radius: Nonnegative
    units: list[Unit]
    candidates: list[Candidate]
    actions: list[Action]
    landmarks: list[Landmark]
    roads: list[Edge]
    notes: list[str]


class Question(Model):
    id: str
    kind: str
    label: str
    partition: list[str]
    quality: Probability
    reliability: Probability
    likelihood: dict[str, list[Probability]]
    duration: Nonnegative
    expected_duration: Nonnegative
    timeout: Nonnegative
    gain: Nonnegative
    reduction: float
    uncovered: Nonnegative
    value: float


class Window(Model):
    unit: str | None
    edges: list[Segment]
    usable: Nonnegative
    seconds: Nonnegative
    allowed: bool
    reason: str


class Decision(Model):
    p: list[Probability]
    best: int | None
    loss: Nonnegative | None
    losses: list[Nonnegative | None]
    ask: str | None
    reason: str
    escalate: bool
    questions: list[Question]
    window: Window
    entropy: Nonnegative


class Event(Strict):
    id: str
    revision: int
    v: Literal[1] = 1
    kind: str


class Observation(Model):
    question: str
    answer: Answer
    source: str
    language: Language
    at: Nonnegative
    ignored: bool


class Discovery(Strict):
    unit: str
    site: str
    target: str
    point: Point
    at: Nonnegative


class Incident(Model):
    id: str
    v: Literal[1]
    scenario: str
    revision: int
    updated: str
    phase: Literal[
        "review", "moving", "hold", "committed", "discovered", "complete", "escalated"
    ]
    discovery: Discovery | None = None
    elapsed: Nonnegative
    progress: Nonnegative
    language: Language
    observations: list[Observation]
    unit: str | None
    mode: str
    stale: bool
    changes: list[str]
    scene: Scene
    decision: Decision
    message: str
    depth: int
    selected: int | None
    result: dict | None
    graph: str
    model: str
    disputed: bool
    withdrawn: list[str]
    scope: str
    scriptIndex: int
