"""Provider tests use httpx.MockTransport. No external keys or API usage."""

import json

import httpx
import pytest

from backend.app.integrations.models import Profile, Unavailable, assist
from backend.app.integrations.ports import (
    FixtureSource,
    ReplaySource,
    SyntheticReceipt,
    preview,
)
from backend.app.integrations.speech import confirmed
from backend.app.integrations.valhalla import RouteFailure, Valhalla
from backend.app.schemas import Command
from backend.app.simulation import create, transition


def configured(provider):
    return Profile(
        provider,
        "gpt-6.3-astra" if provider == "gpt6" else "example",
        "synthetic-only",
        "my-demo-project",
        "demo",
        True,
        True,
    )


@pytest.mark.parametrize(
    "provider,task",
    [
        ("deepseek", "review"),
        ("openrouter", "review"),
        ("gemini", "wording"),
        ("vertex", "explain"),
        ("qwen", "wording"),
        ("local", "explain"),
        ("gpt6", "review"),
    ],
)
def test_mock_contract(provider, task):
    data = {
        "review": {
            "findings": [
                {
                    "topic": "approval",
                    "severity": "high",
                    "risk": "stale",
                    "adversarial_test": "duplicate",
                }
            ]
        },
        "wording": {"meaning": "uncertain", "concern": "ambiguity"},
        "explain": {"first": "cost"},
    }[task]

    def route(request):
        assert b"truth" not in request.content and request.method == "POST"
        payload = (
            {
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": json.dumps(data)}],
                    }
                ]
            }
            if provider == "gpt6"
            else {"choices": [{"message": {"content": json.dumps(data)}}]}
        )
        return httpx.Response(200, json=payload)

    value = assist(configured(provider), task, transport=httpx.MockTransport(route))
    if task == "explain":
        assert value == assist(Profile()) and next(iter(value)) == "cost"
    else:
        assert value == data


@pytest.mark.parametrize("status", [200, 429, 503, 408, 0])
def test_unsupported(status):
    def send(req):
        if status == 0:
            raise httpx.ReadTimeout("simulated")
        if status == 408:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"content": '{"first":"unknown","ETA":23}'}}
                    ]
                },
            )
        return httpx.Response(status, content=b"malformed")

    with pytest.raises(Unavailable):
        assist(configured("local"), transport=httpx.MockTransport(send))
    with (
        httpx.Client(transport=httpx.MockTransport(send)) as client,
        pytest.raises(RouteFailure),
    ):
        Valhalla(client).route((20, 85), (20.5, 85))


def test_model_free_and_denied():
    assert "cost" in assist(Profile())
    for profile in [
        Profile("astra-pro"),
        Profile("deepseek", "example"),
        Profile("deepseek", "example", approved=True, price_checked=True),
    ]:
        with pytest.raises(Unavailable):
            assist(profile, "review")
    with pytest.raises(ValueError):
        assist(Profile(), language="xx")


def test_swap_ports():
    source = FixtureSource()
    data = source.read()
    data["extra"] = "harmless"
    result = preview(source)
    assert preview(ReplaySource(data)) == result
    with pytest.raises(TimeoutError):
        preview(ReplaySource(None))
    with pytest.raises(ValueError):
        preview(source, after=10)
    for bad in [
        {"fleet": []},
        {"traffic": []},
        {"version": "synthetic/2"},
        {"simulation": False},
    ]:
        with pytest.raises(ValueError):
            preview(ReplaySource(data | bad))
    data["caller"] = {
        "question": result["ask"],
        "answer": "yes",
        "human_confirmed": True,
    }
    assert preview(ReplaySource(data))["p"][1] > 0.9
    data["fleet"][0]["age_s"] = 16
    with pytest.raises(ValueError):
        preview(ReplaySource(data))


def test_consent():
    s = create("test", "S01", "sample")
    with pytest.raises(PermissionError):
        confirmed(s, "draft", "yes", False)
    accepted = confirmed(s, "draft", "yes", True)
    assert accepted["p"][1] > 0.9 and not s["observations"]
    receipt = SyntheticReceipt()
    with pytest.raises(PermissionError):
        receipt.record(accepted)
    state = transition(accepted, Command(kind="approve", key="abcdefgh", revision=1))
    assert receipt.record(state) == receipt.record(state) and len(receipt.records) == 1
