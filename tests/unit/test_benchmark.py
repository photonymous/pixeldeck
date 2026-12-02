"""Frame times of the worst cases against the 16 ms budget (PLAN.md, 4.7).
Warns over budget; fails only beyond twice the budget, so a slow machine does
not block work."""

import time
import warnings

import pytest

from devtools.driver import Driver

pytestmark = pytest.mark.commit
BUDGET_MS = 16


def worst(name, d, step):
    times = []
    for n in range(12):
        step(d, n)
        t = time.perf_counter()
        d.app.frame()
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    return times[len(times) // 2], times[-1]


CASES = {
    "dragging the pile on the busiest slide": (
        lambda: Driver().open_sample(4).drag((183, 100), (312, 161)).down(232, 134),
        lambda d, n: d.move(232 - n, 134 - n)),
    "the pointer moving over the tallest menu": (
        lambda: Driver().open_sample(4).key("Alt+s"),
        lambda d, n: d.move(30, 20 + n * 9)),
    "a dissolve": (
        lambda: Driver().open_sample(1).key("Shift+F5").at(0).key("Right"),
        lambda d, n: d.at(20 + n * 30)),
    "a GIF slide playing": (
        lambda: Driver().open_sample(6),
        lambda d, n: d.at(n * 100)),
}


@pytest.mark.parametrize("case", list(CASES))
def test_frame_time(case):
    make, step = CASES[case]
    median, slowest = worst(case, make(), step)
    print(f"{case}: median {median:.1f} ms, slowest {slowest:.1f} ms")
    if median > BUDGET_MS:
        warnings.warn(f"{case}: median frame {median:.1f} ms is over the {BUDGET_MS} ms budget")
    assert median <= 2 * BUDGET_MS
