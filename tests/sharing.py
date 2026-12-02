"""The tests shared out among several processes, run at once (`./check`).

Every process collects all the tests and keeps its own share: the tests
are dealt out longest first, each to the process with the least work so
far, by how long each took the last time (`check.times`, beside `check`,
kept out of the repository). Every process deals the same way from the
same times, so between them they run every test exactly once.

A process is told its share by PIXELDECK_SHARE ("2/16": the third of 16)
and writes what it did, as JSON, to the file PIXELDECK_SHARE_REPORT names:
how many tests passed, failed and so on, how long each took, and the
Quick tests that took too long.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List

UNKNOWN = 0.01            # the time of a test that has no time yet
_times: Dict[str, float] = {}
_outcomes: Dict[str, int] = {}
_counts = {"left_out": 0, "selected": 0}


def sharing() -> bool:
    return bool(os.environ.get("PIXELDECK_SHARE"))


def read_times(path: str) -> Dict[str, float]:
    try:
        with open(path, encoding="utf-8") as fp:
            got = json.load(fp)
        return {str(k): float(v) for k, v in got.items()}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def deal(names: List[str], times: Dict[str, float], n: int) -> List[int]:
    """Which of n processes runs each test. The tests are cut into runs,
    each of tests next to each other in one file, short enough to be
    dealt out evenly; the runs are dealt longest first, each to the process
    with the least work so far (the lowest numbered of those tied). A test
    keeps the tests before it in its file, whose drawings and pictures it
    may find already made, as it would in one process."""
    took = [times.get(name, UNKNOWN) for name in names]
    most = sum(took) / (4 * n)
    runs: List[List[int]] = []
    for i, name in enumerate(names):
        file = name.split("::")[0]
        if not runs or names[runs[-1][0]].split("::")[0] != file or sum(took[j] for j in runs[-1]) >= most:
            runs.append([])
        runs[-1].append(i)
    load = [0.0] * n
    out = [0] * len(names)
    for run in sorted(runs, key=lambda r: (-sum(took[j] for j in r), r[0])):
        k = load.index(min(load))
        for i in run:
            out[i] = k
        load[k] += sum(took[i] for i in run)
    return out


def left_out(items) -> None:
    """Tests the markers left out (not those of the other processes'
    shares, which are left out last)."""
    if not _counts["selected"]:
        _counts["left_out"] += len(items)


def keep_share(config, items) -> None:
    """Only this process's share of `items` (what the markers left)."""
    if not sharing():
        return
    k, n = (int(v) for v in os.environ["PIXELDECK_SHARE"].split("/"))
    _counts["selected"] = len(items) or -1
    times = read_times(os.environ.get("PIXELDECK_TIMES", ""))
    owners = deal([it.nodeid for it in items], times, n)
    mine = [it for it, owner in zip(items, owners) if owner == k]
    others = [it for it, owner in zip(items, owners) if owner != k]
    if others:
        config.hook.pytest_deselected(items=others)
    items[:] = mine


def took(report) -> None:
    """A test's setup, run or teardown done: its time, and how it went."""
    if not sharing():
        return
    _times[report.nodeid] = _times.get(report.nodeid, 0.0) + report.duration
    if report.when == "call" or (report.when == "setup" and not report.passed):
        _outcomes[report.nodeid] = report.outcome
    if report.when != "call" and report.failed:
        _outcomes[report.nodeid] = "error"


def write_report(session, slow) -> None:
    counts: Dict[str, int] = {}
    for outcome in _outcomes.values():
        counts[outcome] = counts.get(outcome, 0) + 1
    out = {"left_out": _counts["left_out"], "counts": counts,
           "times": _times, "slow": [[d, name] for d, name in slow]}
    with open(os.environ["PIXELDECK_SHARE_REPORT"], "w", encoding="utf-8") as fp:
        json.dump(out, fp)
