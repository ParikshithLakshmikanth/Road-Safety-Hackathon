"""F07 full private bank and two public replay traces per case."""

import json
import shutil
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.api import build
from backend.app.simulation.fixtures import BANK
from scripts.validate import BRANCHES, IDS, exercise, manifest


@pytest.fixture(scope="module")
def api():
    with TestClient(build("sqlite:///:memory:")) as client:
        yield client


@pytest.mark.parametrize("sid", IDS)
def test_F07_replay_and_oracles(api, sid):
    a, b = [exercise(api, sid, branch) for branch in BRANCHES]
    assert [e["digest"] for e in a["events"]] != [e["digest"] for e in b["events"]]
    assert a["graph"] == b["graph"]
    for case in [a, b]:
        assert case["phase"] == "escalated" or case["outcome"]["arrival"] > 0


def test_F07_manifest_negative_controls():
    with tempfile.TemporaryDirectory() as folder:
        check_corrupt_bank(Path(folder))


def check_corrupt_bank(tmp_path):
    manifest()
    bank = tmp_path / "scenarios"
    shutil.copytree(BANK, bank)
    path = bank / "S02.json"
    original = json.loads(path.read_text(encoding="utf8"))
    path.unlink()
    with pytest.raises(AssertionError):
        manifest(bank)
    path.write_bytes((BANK / "S01.json").read_bytes())
    with pytest.raises(AssertionError):
        manifest(bank)
    original["alt"] = original["script"]
    path.write_text(json.dumps(original), encoding="utf8")
    with pytest.raises(AssertionError):
        manifest(bank)
