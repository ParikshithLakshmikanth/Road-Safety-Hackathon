"""Evidence aggregation only. Missing proof never increments a counter."""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path


def read(name):
    f = Path(name)
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


def fingerprint():
    code = hashlib.sha256()
    sources = {
        Path(name)
        for name in [
            "run.py",
            "Dockerfile",
            "compose.yaml",
            "requirements.txt",
            "frontend/package-lock.json",
            "frontend/package.json",
            "frontend/tsconfig.json",
            "frontend/vite.config.ts",
            "frontend/index.html",
            "experiments/protocol.json",
        ]
    }
    for folder in [
        "backend",
        "frontend/src",
        "scripts",
        "tests",
        "experiments",
        "data",
    ]:
        for f in Path(folder).rglob("*"):
            if f.suffix in {
                ".py",
                ".tsx",
                ".ts",
                ".css",
                ".sql",
                ".txt",
                ".geojson",
                ".osm",
            } or (f.suffix == ".json" and folder in ("backend", "data")):
                sources.add(f)
    for f in sorted(sources, key=Path.as_posix):
        code.update(f.as_posix().encode() + b"\0")
        code.update(hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).digest())
    return code.hexdigest()


def evidence(name, source):
    info = read("artifacts/" + name + ".json")
    return info if info.get("source_sha256") == source else {}


def build(full=False):
    scenarios = read("docs/SCENARIOS.json")
    experience = read("docs/experience.json")
    browser = read("docs/browser.json")
    source = fingerprint()
    profile = evidence("integration", source)
    native = evidence("native", source)
    val = read("artifacts/valhalla.json")
    load = read("docs/load.json")
    held = read("experiments/reports/heldout.json")
    stress = read("experiments/reports/stress.json")
    components = read("artifacts/components.json")
    tests = Path("artifacts/tests.xml")
    cases = ET.parse(tests).findall(".//testcase") if tests.exists() else []
    good = [
        c.get("name")
        for c in cases
        if not any(c.find(t) != None for t in ("failure", "error", "skipped"))
    ]

    def passed(part):
        return any(part in name for name in good)

    valid = []
    traces = set()
    for n in range(1, 51):
        key = f"S{n:02}"
        row = scenarios.get("cases", {}).get(key, {})
        if (
            all(
                row.get(k)
                for k in ("backend", "decision", "replay", "ui", "counterfactual")
            )
            and "failure" not in row
        ) and all(browser.get(key, {}).get(k) is True for k in ["script", "alt"]):
            valid.append(key)
            traces.update(t["digest"] for t in row["traces"].values())
    ux = experience.get("passed") is True
    proofs = {
        "F01": passed("F01_real_corridor") and experience.get("osm", False),
        "F02": passed("F02_recovery") and "S06" in valid,
        "F03": passed("F03_astar")
        and passed("F03_update_after_approval")
        and passed("F03_expiry")
        and "S24" in valid,
        "F04": passed("hand_loss") and "S07" in valid,
        "F05": len(experience.get("languages", [])) == 4 and "S35" in valid,
        "F06": ux and components.get("success") and passed("answer_once_and_ws"),
        "F07": len(valid) == 50
        and len(traces) >= 100
        and experience.get("guided")
        == ["S01", "S02", "S06", "S21", "S22", "S45", "S50"]
        and passed("F07_idempotent_launch")
        and passed("F07_distinct_geometry")
        and "library" in experience.get("screens", [])
        and {
            "guided launch after outage",
            "lost launch acknowledgement",
            "profile change",
        }.issubset(experience.get("faults", [])),
        "F08": passed("F08_bootstrap") and "policies" in experience.get("screens", []),
        "I01": passed("I01_hand_cost") and "S22" in valid,
        "I02": passed("F08_exact_tree") and passed("hand_loss") and "S21" in valid,
        "I03": passed("fixed_deadline") and "S46" in valid,
        "I04": passed("authorized_time_only")
        and passed("clock_lease")
        and "S45" in valid,
        "I05": all(x in valid for x in ["S03", "S31", "S32", "S33", "S34"]),
        "I06": passed("I06_median")
        and passed("I06_bounded_recovery")
        and passed("I06_competing_backup")
        and "compare-Leaflet" in experience.get("screens", []),
        "I07": all(f"S{x:02}" in valid for x in range(35, 42)),
        "I08": passed("I08_drilldown")
        and passed("I08_contract")
        and "heat" in experience.get("screens", []),
    }
    views = {
        "command": ux,
        "incident": "stale broadcast" in experience.get("faults", []),
        "engine": passed("I01_hand_cost") and "S21" in valid,
        "simulation": bool(valid),
        "comparison": proofs["I06"],
        "analytics": proofs["F08"],
        "replay": proofs["F07"],
    }
    maps = set(experience.get("maps", []))
    for i in range(1, 7):
        maps.intersection_update(browser.get(f"S{i:02}", {}).get("renderers", []))
    primary = set(held.get("primary", [])) & {
        r["policy"] for r in held.get("metrics", []) if r["trials"] == 4000
    }
    targets = {
        "core": 8,
        "innovations": 8,
        "scenarios": 50,
        "traces": 100,
        "experiences": 7,
        "languages": 4,
        "policies": 4,
        "renderers": 2,
        "databases": 2,
        "routing": 2,
        "real_map": 1,
    }
    counters = {
        "core": sum(bool(v) for k, v in proofs.items() if k.startswith("F")),
        "innovations": sum(bool(v) for k, v in proofs.items() if k.startswith("I")),
        "scenarios": len(valid),
        "traces": len(traces),
        "experiences": sum(bool(x) for x in views.values()),
        "languages": len(set(experience.get("languages", []))),
        "policies": len(primary),
        "renderers": len(maps),
        "databases": int(passed("authority_journal"))
        + int(bool(profile.get("postgis"))),
        "routing": int(passed("F03_astar"))
        + int(
            bool(profile.get("valhalla") and val.get("pairs") and val["failures"] == 0)
        ),
        "real_map": int(bool(proofs["F01"])),
    }
    missing = [name for name in targets if counters[name] < targets[name]]
    demo = bool(
        native
        and not set(missing).difference({"databases", "routing"})
        and len(good) == len(cases)
        and components.get("success")
        and scenarios.get("required_ui")
    )
    local = bool(
        demo
        and not missing
        and load.get("passed")
        and read("docs/container.json").get("route_change")
        and read("docs/container.json").get("launched") == valid
        and stress.get("trials") == 5000
        and all(profile.get(k) for k in ("docker", "local", "whisper"))
    )
    providers = {
        k: "mock-tested" if passed("mock_contract[" + k) else "untested"
        for k in ["gpt6", "deepseek", "openrouter", "gemini", "vertex", "qwen"]
    }
    providers.update(
        {
            "astra-pro": "unavailable",
            "local Qwen": "local-tested" if profile.get("local") else "unverified",
            "Whisper": "local-tested" if profile.get("whisper") else "unverified",
            "external spending": "blocked",
            "GitHub Actions": "untested",
            "Antigravity": "unavailable",
        }
    )
    external = all(
        providers[k] == "live-tested"
        for k in (
            "gpt6",
            "astra-pro",
            "deepseek",
            "openrouter",
            "gemini",
            "vertex",
            "qwen",
        )
    )
    report = {
        "simulation": True,
        "generated": datetime.now(UTC).isoformat(),
        "source_sha256": source,
        "native_source_matches": bool(native),
        "integration_source_matches": bool(profile),
        "demo_verified": demo,
        "local_profiles_verified": local,
        "external_verified": external,
        "full_stack_verified": local
        and external
        and providers["GitHub Actions"] == "tested"
        and providers["Antigravity"] == "tested",
        "checks": proofs,
        "experiences": views,
        "targets": targets,
        "counts": counters,
        "missing": missing,
        "scenarios": valid,
        "python_passed": len(good),
        "python_other": len(cases) - len(good),
        "components_passed": components.get("numPassedTests", 0),
        "providers": providers,
        "load_integrity": load.get("passed"),
        "warm_target_met": load.get("target_met"),
        "caveats": [
            "Counts measure named acceptance checks only",
            "Synthetic simulation. No safety or field validation",
            "No live external AI or hosted CI",
            "Incomplete OSM restrictions. Translations pending review",
        ],
    }
    Path("docs/release.json").write_text(json.dumps(report, indent=2) + "\n")
    if profile.get("valhalla"):
        Path("docs/valhalla.json").write_text(json.dumps(val, indent=2) + "\n")
    print("Demo", demo, "Local profiles", local, counters)
    if not demo or full and not local:
        raise SystemExit("Incomplete local verification, inspect docs/release.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--full", action="store_true")
    build(cli.parse_args().full)
