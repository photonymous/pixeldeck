"""Work that takes a while, done beside the program, with a box that shows
how far it has got (the progress box). Bringing in a large picture is such
work (pixels/incoming.py): reading it, looking at it and making it smaller
can take seconds for a photograph of many megapixels.

`run(ed, title, text, work, then)` starts `work(report)`, which calls
`report(done)` (0 to 1) as it goes, and gives its result to `then` when it
is finished. The work runs in a thread of its own, so the program keeps
drawing and Esc is heard; it only computes, and touches nothing of the
program's, which takes its result in `tick`. The box appears only once the
work has taken `SHOW_AFTER` ms, so quick work shows nothing at all; until
then the keys wait as they do behind any box. Esc stops the work (`report`
raises `Canceled` the next time it is called) and nothing is added.

On a platform without threads to spare (`Platform.background_work` false:
the scripted tests), the work is done at once, before `run` returns.
"""

from __future__ import annotations

import threading
from typing import Callable, Optional

from ..pixels.events import Key
from ..pixels.incoming import Canceled
from ..ui import theme as T
from ..ui.boxtext import PAD, ROW_H, box_foot, box_panel, fit_moved, font, foot_h, shortened, text_w, BODY
from .pickers.base import Picker

SHOW_AFTER = 333             # ms of work before the box appears
POLL_MS = 50                 # how often it looks to see whether the work is done
WIDTH = 150
BAR_H = 7


class Job:
    """`work(report)` running, in a thread or at once."""

    def __init__(self, work: Callable, background: bool = True):
        self.work = work
        self.done = 0.0                      # how far it has got, 0 to 1
        self.finished = False
        self.stopped = False                 # Esc: the work stops at its next report
        self.result = None
        self.error: Optional[BaseException] = None
        if background:
            threading.Thread(target=self.run, daemon=True).start()
        else:
            self.run()

    def report(self, done: float) -> None:
        if self.stopped:
            raise Canceled()
        self.done = max(self.done, min(1.0, done))

    def run(self) -> None:
        try:
            self.result = self.work(self.report)
        except Canceled:
            self.stopped = True
        except Exception as e:               # handed to the program, which says what went wrong
            self.error = e
        self.finished = True


class Working(Picker):
    """The progress box: its heading, a line saying what is being done, the
    bar with how much of it is done, and `Esc:cancel`."""
    help_name = "box.working"
    help_title = "PICTURE"
    lets_zoom = False
    keys = [[("Esc", "cancel")]]

    def __init__(self, ed, title: str, text: str, job: Job, then: Callable, failed: Callable):
        super().__init__(ed, ed.app.picker_at())
        self.title, self.text, self.job = title, text, job
        self.then, self.failed = then, failed
        self.started = ed.app.now

    def shows(self, now: int) -> bool:
        return now - self.started >= SHOW_AFTER

    def chosen(self) -> tuple:
        return ()

    def size(self):
        return WIDTH, BODY + 2 * ROW_H + BAR_H + 3 + foot_h(self.keys)

    def tick(self, now: int) -> None:
        if self.closed or not self.job.finished:
            return
        self.close()
        if self.job.error is not None:
            self.failed(self.job.error)
        elif not self.job.stopped:
            self.then(self.job.result)

    def next_wake(self, now: int) -> Optional[int]:
        if self.job.finished:
            return 1
        return min(POLL_MS, self.started + SHOW_AFTER - now) if not self.shows(now) else POLL_MS

    def cancel(self) -> None:
        self.job.stopped = True
        self.close()

    def enter(self) -> None:
        pass

    def key(self, ev: Key) -> None:
        pass

    def explain(self) -> None:
        if self.shows(self.ed.app.now):
            super().explain()

    def draw(self, c, ctx=None) -> None:
        if not self.shows(self.ed.app.now):
            self.box = (0, 0, 0, 0)
            return
        super().draw(c, ctx)

    def paint(self, c, x: int, y: int):
        w, h = self.size()
        x, y = fit_moved(x, y, w, h)
        box_panel(c, x, y, w, h, self.title)
        f = font()
        c.text(x + PAD, y + BODY + 1, shortened(self.text, w - 2 * PAD), f, T.DIM)
        by = y + BODY + ROW_H + 3
        done = round(self.job.done * 100)
        percent = f"{done}%"
        bw = w - 2 * PAD - text_w("100%") - 4
        c.frame(x + PAD, by, bw, BAR_H, T.TEXT)
        c.fill_rect(x + PAD + 2, by + 2, (bw - 4) * done // 100, BAR_H - 4, T.HOT)
        c.text(x + PAD + bw + 4, by + 1, percent, f, T.TEXT)
        box_foot(c, x, y, w, h, self.keys)
        return (x, y, w, h)


def run(ed, title: str, text: str, work: Callable, then: Callable, failed: Callable) -> None:
    """Do `work(report)` and give its result to `then`, showing the
    progress box if it takes a while; `failed(error)` if it raised."""
    job = Job(work, ed.app.platform.background_work)
    if job.finished:
        if job.error is not None:
            failed(job.error)
        elif not job.stopped:
            then(job.result)
        return
    ed.app.stack.push(Working(ed, title, text, job, then, failed))
