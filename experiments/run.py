"""Run a fixed, bounded, offline simulation batch as a CLI worker."""

import argparse
import gzip
import json
import os
import time
from collections import Counter

import numpy as np
import pandas as pd

from backend.app.decision import plan, posterior
from backend.app.simulation.fixtures import checksum, load
from experiments.corridors import CFG, ROOT, corridor
from experiments.paired import evaluate, perturb

POLICIES = CFG["primary"] + CFG["ablations"]
REPORTS = ROOT / "reports"
PRIVATE = ROOT.parent / "artifacts" / "experiments"


def corpus(study):
    if study == "heldout":
        return [corridor(layout) for layout in CFG[study]["layouts"]]
    nums = [1, 2, 6, 21, 22, 45, 50] if study == "smoke" else range(1, 51)
    return [load(f"S{i:02d}") for i in nums]


def mean(series):
    return float(series.mean()) if series.count() else None


def paired_interval(rows, baseline, common):
    """Bootstrap complete pairs by synthetic layout to account for within-layout dependence."""
    x = rows.set_index("trial")
    delta = (x.arrival_s - baseline).dropna()
    z = pd.DataFrame({"cluster": x.scenario.loc[delta.index], "delta": delta})
    groups = z.groupby("cluster").delta.agg(["sum", "size"]).to_numpy()
    n = len(groups)
    ci = [None, None]
    if n >= 2:
        choices = np.random.default_rng(CFG["seed"]).integers(
            n, size=(CFG["bootstrap"], n)
        )
        sums = groups[choices].sum(axis=1)
        ci = np.quantile(sums[:, 0] / sums[:, 1], [0.025, 0.975]).tolist()
    # Missing times are capped only for this explicit sensitivity analysis.
    cap = CFG["missing_time_floor_s"]
    capped = x.arrival_s.fillna(cap).clip(upper=cap) - baseline.fillna(cap).clip(
        upper=cap
    )
    return {
        "pairs": len(delta),
        "layouts": n,
        "delta_s": mean(delta),
        "low": ci[0],
        "high": ci[1],
        "all_complete_n": len(common),
        "all_complete_delta_s": mean(delta.reindex(common)),
        "capped_delta_s": mean(capped),
    }


def metrics(rows, baseline, common):
    arrival = rows.arrival_s.dropna()
    return dict(
        trials=len(rows),
        arrived=len(arrival),
        excluded=len(rows) - len(arrival),
        missed=int(rows.missed.sum()),
        empty=int((rows.n == 0).sum()),
        mean_s=mean(arrival),
        p90_s=float(arrival.quantile(0.9)) if len(arrival) else None,
        committed=int(rows.approved.sum()),
        wrong=mean(rows.wrong),
        correct=mean(rows.correct),
        extra_m=mean(rows.extra_m),
        questions=mean(rows.questions),
        asking_s=mean(rows.asking_s),
        confirmations=int(rows.confirmed.sum()),
        confirm_s=mean(rows.confirm_s),
        confirmed_accuracy=mean(rows.confirmed_correct),
        unresolved=mean(rows.unresolved),
        expected_regret_s=mean(rows.expected_regret_s),
        regret_s=mean(rows.regret_s),
        shared_eligible=mean(rows.shared_eligible),
        shared=mean(rows.shared),
        escalated=mean(rows.escalation),
        reviewed=mean(rows.reviewed),
        **paired_interval(rows, baseline, common),
    )


def summarise(df, study, graphs):
    arrivals = df.pivot(index="trial", columns="policy", values="arrival_s")
    if set(arrivals.columns) != set(POLICIES) or len(df) != len(arrivals) * len(
        POLICIES
    ):
        raise ValueError("Missing or duplicated trial-policy pair")
    common = arrivals.dropna().index
    report = {
        "study": study,
        "simulation": True,
        "version": CFG["version"],
        "seed": CFG[study]["trial_seed"],
        "manifest": checksum(CFG),
        "graphs": graphs,
        "trials": len(arrivals),
        "primary": CFG["primary"],
        "metrics": [],
        "sensitivity": [],
        "uncertainty": [],
        "histogram": [],
        "failures": {},
        "subgroups": [],
    }
    for policy in POLICIES:
        rows = df[df.policy == policy]
        report["metrics"].append(
            dict(policy=policy, **metrics(rows, arrivals.network, common))
        )
        report["failures"][policy] = dict(Counter(rows.excluded.dropna()))
        for delay in CFG["review_delay_s"]:
            simulated = rows.arrival_s + (delay - CFG["base_review_s"]) * rows.reviewed
            report["sensitivity"].append(
                {"policy": policy, "delay": delay, "mean_s": mean(simulated)}
            )
        for sigma, group in rows.groupby("sigma"):
            report["uncertainty"].append(
                {
                    "policy": policy,
                    "sigma": int(sigma),
                    "trials": len(group),
                    "error": mean(group.wrong),
                    "mean_s": mean(group.arrival_s),
                    "questions": mean(group.questions),
                    "confirmations": int(group.confirmed.sum()),
                    "confirmed_accuracy": mean(group.confirmed_correct),
                }
            )
        counts, _ = np.histogram(
            rows.arrival_s.dropna(), np.r_[np.arange(0, 451, 30), np.inf]
        )
        for i, n in enumerate(counts):
            report["histogram"].append(
                {"policy": policy, "seconds": i * 30, "n": int(n)}
            )
        if policy == "onequestion":
            for field in (
                "scenario",
                "missing_tag",
                "visible_sign",
                "offline_units",
                "dropped",
                "outage",
                "stale",
            ):
                for value, g in rows.groupby(field):
                    report["subgroups"].append(
                        {
                            "field": field,
                            "value": str(value),
                            "n": len(g),
                            "error": mean(g.wrong),
                            "excluded": int(g.unresolved.sum()),
                            "mean_s": mean(g.arrival_s),
                        }
                    )
    return report


def horizon(state, meta):
    """Price a two-question tree using a greedy or exact first split, then optimal final split."""
    kw = {"reliability": meta["reliability"], "duration": meta["duration"]}
    root = plan(state, **kw)
    if root["escalate"] or meta["outage"] or not root["questions"]:
        return None
    exact = plan(state, depth=2, **kw)
    greedy_cost = root["loss"]
    if root["ask"]:
        q = root["questions"][0]
        greedy_cost = q["expected_duration"]
        for answer, likelihood in q["likelihood"].items():
            mass = float(np.dot(root["p"], likelihood))
            branch = state if answer != "blind" else dict(state, landmarks=[])
            sub = plan(branch, posterior(root["p"], likelihood), [q["id"]], **kw)
            can_ask = answer not in ("unavailable", "left", "conflict")
            greedy_cost += mass * (
                sub["loss"]
                - (sub["questions"][0]["value"] if sub["ask"] and can_ask else 0)
            )
    exact_cost = exact["loss"] - (exact["questions"][0]["value"] if exact["ask"] else 0)
    if exact_cost > greedy_cost + 1e-6:
        raise ArithmeticError("Lookahead lost to an admissible policy")
    return {
        "trial": meta["trial"],
        "greedy_s": greedy_cost,
        "exact_s": exact_cost,
        "different": root["ask"] != exact["ask"],
    }


def readable(report):
    text = [
        f"# Synthetic {report['study']} experiment",
        "",
        f"{report['trials']:,} paired incidents across {len(report['graphs'])} synthetic layouts.",
        "Arrival excludes unresolved trials. Differences use common arrivals with the network benchmark.",
        "Intervals resample layouts. The last two columns show sensitivity to excluding all incomplete sets",
        "and capping elapsed time at 900 s with every unresolved case assigned the cap.",
        "These experiments assess synthetic routing behaviour. They do not establish real-world outcomes.",
        "",
        "| Policy | Arrived | Mean s | P90 s | Wrong % | Questions | Paired Δ s | 95% interval | Complete Δ | Capped Δ |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]

    def num(v, scale=1):
        return f"{v * scale:.2f}" if v is not None else "—"

    for m in report["metrics"]:
        text.append(
            f"| {m['policy']} | {m['arrived']} | {num(m['mean_s'])} | {num(m['p90_s'])} | "
            f"{num(m['wrong'], 100)} | {num(m['questions'])} | {num(m['delta_s'])} | "
            f"{num(m['low'])} to {num(m['high'])} | {num(m['all_complete_delta_s'])} | {num(m['capped_delta_s'])} |"
        )
    text += ["", "## Unresolved trials by policy", ""]
    for policy, groups in report["failures"].items():
        text.append(
            f"- {policy} — "
            + (", ".join(f"{k} ({v})" for k, v in sorted(groups.items())) or "none")
        )
    text.extend(
        [
            "",
            "See [methods](../../docs/EVALUATION.md) and the matching JSON and CSV for all denominators, subgroup failures, review delays and uncertainty bins.",
            "",
        ]
    )
    return "\n".join(text)


def publish(path, data):
    temp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    temp.write_bytes(data)
    temp.replace(path)


def run(study):
    start = time.perf_counter()
    fixtures = corpus(study)
    graphs = {f["id"]: checksum(f["graph"]) for f in fixtures}
    if len(graphs) != len(fixtures):
        raise ValueError("Duplicate layout")
    if study != "heldout" and set(graphs.values()) & {
        checksum(corridor(l)["graph"]) for l in CFG["heldout"]["layouts"]
    }:
        raise ValueError("Overlap with held-out suite")
    trials, points, planning = [], [], []
    for fixture in fixtures:
        for index in range(CFG[study]["per_layout"]):
            state, meta = perturb(fixture, CFG[study]["trial_seed"], index)
            trials.extend(evaluate(state, meta))
            points.append(
                [
                    meta["trial"],
                    meta["scenario"],
                    *state["gps"],
                    meta["hour"],
                    meta["sigma"],
                    len(state["candidates"]),
                ]
            )
            if study == "smoke" and (result := horizon(state, meta)):
                planning.append(result)
    df = pd.DataFrame(trials)
    del trials
    report = summarise(df, study, graphs)
    if study == "smoke":
        report["horizon"] = planning
    REPORTS.mkdir(exist_ok=True)
    PRIVATE.mkdir(exist_ok=True, parents=True)
    df.to_csv(PRIVATE / f"{study}.trials.csv", index=False, float_format="%.9g")
    pd.DataFrame(report["metrics"]).assign(simulation=True, study=study).to_csv(
        REPORTS / f"{study}.csv", index=False, float_format="%.9g", lineterminator="\n"
    )
    publish(
        REPORTS / f"{study}.points.json.gz",
        gzip.compress(json.dumps(points, separators=(",", ":")).encode(), mtime=0),
    )
    publish(
        REPORTS / f"{study}.json",
        json.dumps(report, indent=2, allow_nan=False).encode(),
    )
    publish(REPORTS / f"{study}.md", readable(report).encode())
    print(
        f"{study} {report['trials']} paired trials {len(df)} policy rows in {time.perf_counter() - start:.2f}s"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=["smoke", "stress", "heldout", "all"])
    study = parser.parse_args().study
    for name in ["smoke", "stress", "heldout"] if study == "all" else [study]:
        run(name)
