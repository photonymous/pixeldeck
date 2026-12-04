"""Test tiers and their time limits (PLAN.md, section 4.0).

Tests marked `commit` run in `./check commit` and `./check full`; tests marked
`full` only in `./check full`. Everything else is Quick. In the Quick tier a
single test may take at most 30 ms; the run fails otherwise and names it.
`./check` scales that limit by this machine's speed relative to the
reference machine (PIXELDECK_TEST_SCALE; check, devtools/bench.py).

`./check` runs the tests in several processes at once, each its own share
of them (tests/sharing.py); the hooks here take a process's share and
write down what it did.
"""

import os
import sys

import pytest

from tests import sharing

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

QUICK_TEST_LIMIT = 0.030 * float(os.environ.get("PIXELDECK_TEST_SCALE")
                                 or os.environ.get("PIXELDECK_CHECK_SCALE") or 1)
_slow = []


def pytest_configure(config):
    config.addinivalue_line("markers", "commit: runs in ./check commit and ./check full")
    config.addinivalue_line("markers", "full: runs only in ./check full")


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    """In one of `./check`'s processes: only its share of the tests."""
    sharing.keep_share(config, items)


def pytest_deselected(items):
    sharing.left_out(items)


def pytest_runtest_logreport(report):
    sharing.took(report)
    if report.when == "call" and os.environ.get("PIXELDECK_TIER") == "quick":
        if report.duration > QUICK_TEST_LIMIT:
            _slow.append((report.duration, report.nodeid))


def pytest_sessionfinish(session, exitstatus):
    if sharing.sharing():
        sharing.write_report(session, _slow)      # ./check names the slow ones, of every process
        if _slow and exitstatus == 0:
            session.exitstatus = 1
        return
    if _slow and os.environ.get("PIXELDECK_TIER") == "quick":
        print(f"\nQuick tests over {QUICK_TEST_LIMIT * 1000:g} ms (move them to the commit tier):",
              file=sys.stderr)
        for d, n in sorted(_slow, reverse=True):
            print(f"  {d * 1000:6.1f} ms  {n}", file=sys.stderr)
        if exitstatus == 0:
            session.exitstatus = 1


def pytest_addoption(parser):
    parser.addoption("--update-snapshots", action="store_true",
                     help="rewrite tests/snapshots/ from the current program (look at them first)")


@pytest.fixture
def marching_ants(monkeypatch):
    """Ants drawn as marching ants (`--marching-ants`) rather than noise,
    for this test only."""
    from pixeldeck.editor import marks
    monkeypatch.setattr(marks, "ANTS_NOISE", False)


@pytest.fixture(scope="session", autouse=True)
def first_drawing_of_the_sample_deck():
    """Drawing the sample deck's first slide for the first time takes over
    20 ms (its fonts are loaded and its objects drawn, and then kept). It is
    done here, once, so that no test is charged for it: otherwise whichever
    Quick test happens to come first goes over its limit."""
    import gc
    from pixeldeck.doc.render import render_slide
    from devtools import files
    from devtools.driver import sample_deck
    for slide in sample_deck()[0].slides:      # a test that draws every slide would otherwise pay 30 ms more
        render_slide(slide)
    from tests.golden.scenarios import landscape
    landscape()                    # the made-up photograph: 50 ms, the first time, for whichever test needs it
    files.everything()             # the made-up files' GIFs, encoded once: 45 ms, for the first test that lists files
    # The fonts, the sample deck and its drawings stay for the whole run.
    # Set aside, the collector does not walk them again and again, which
    # was costing some unlucky test 15 ms every time it happened to run.
    gc.collect()
    gc.freeze()


@pytest.fixture(autouse=True)
def dark_mode_after_every_test():
    """The theme is one switch for the whole program (ui/theme.py): a test
    that turns Light on must not leave it on for the next."""
    yield
    from pixeldeck.ui import theme
    if theme.mode != theme.DEFAULT_MODE:
        theme.use(theme.DEFAULT_MODE)
