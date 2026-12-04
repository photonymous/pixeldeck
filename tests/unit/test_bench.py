"""The benchmark that scales ./check's time limits (devtools/bench.py)."""

import re

from devtools import bench


def test_the_workload_is_unchanged_or_its_version_was_raised():
    # Results are only comparable if every machine ran the same workload.
    # If this test fails after a change to work() or UNITS, raise
    # bench.VERSION and update the numbers here.
    assert (bench.VERSION, bench.UNITS, bench.work()) == (3, 128, 22768647)


def test_the_processes_shares_are_the_entire_batch_with_no_unit_done_twice():
    for jobs in (1, 3, 16, 200):
        units = [u for k in range(jobs) for u in range(k, bench.UNITS, jobs)]
        assert sorted(units) == list(range(bench.UNITS))


def got(startup, unit, work):
    return {"startup_ms": startup, "unit_ms": unit, "work_ms": work}


def test_each_machine_keeps_its_last_five_results_for_each_number_of_processes():
    data = {"machines": {}}
    info = {"cpu": "x", "cpus": 8, "system": "Linux", "python": "3.14"}
    for ms in (1, 2, 3, 4, 5, 6, 7):
        kept = bench.record(data, "m1", info, 4, got(ms + 100, ms, ms * 10))
    bench.record(data, "m1", info, 1, got(100, 9, 90))
    assert kept == {"startup_ms": [103, 104, 105, 106, 107], "unit_ms": [3, 4, 5, 6, 7],
                    "work_ms": [30, 40, 50, 60, 70]}
    assert bench.results(data, "m1", 4) == kept
    assert bench.results(data, "m1", 1) == {"startup_ms": [100], "unit_ms": [9], "work_ms": [90]}
    assert bench.results(data, "m1", 2) == {}
    assert data["machines"]["m1"]["cpus"] == 8


def test_a_label_is_kept_until_a_new_one_is_given():
    data = {"machines": {}}
    bench.record(data, "m1", {}, 4, got(10, 1, 10), label="desk")
    bench.record(data, "m1", {}, 4, got(10, 1, 10))
    assert data["machines"]["m1"]["label"] == "desk"


def test_the_batch_time_of_a_result_is_its_startup_time_plus_its_work_time():
    assert bench.batches({"startup_ms": [10, 12], "unit_ms": [1, 1], "work_ms": [30, 40]}) == [40, 52]


def test_the_reference_is_frozen_from_the_medians_of_its_machines_results_at_its_number_of_processes():
    data = {"machines": {}}
    for startup, unit, work in ((5, 10, 45), (5, 30, 35), (5, 11, 40), (5, 12, 85), (5, 9, 36)):
        bench.record(data, "r", {}, 16, got(startup, unit, work))
    bench.record(data, "r", {}, 1, got(5, 50, 500))
    ref = bench.frozen(data, "r", 16, {"cpus": 32})
    assert ref == {"version": bench.VERSION, "reference": {"machine": "r", "jobs": 16, "cpus": 32,
                                                           "unit_ms": 11, "batch_ms": 45}}
    assert bench.reference(ref) == (16, 11, 45)
    assert bench.reference(dict(ref, version=bench.VERSION - 1)) is None     # another workload's
    assert bench.reference({}) is None
    assert bench.reference()[0] == 16                                        # devtools/bench.json


def test_the_spread_is_the_median_distance_from_the_median_and_ignores_one_outlier():
    assert bench.spread([10]) == 0
    assert bench.spread([10, 10, 10, 10, 30]) == 0
    assert bench.spread([8, 9, 10, 11, 13]) == 0.1


def test_a_machine_is_named_by_a_short_hash():
    name = bench.machine_id()
    assert re.fullmatch(r"[0-9a-f]{12}", name)
    assert name == bench.machine_id()
