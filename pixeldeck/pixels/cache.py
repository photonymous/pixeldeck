"""A cache that forgets what was used least recently, kept under a limit in
bytes rather than a count: one full-slide picture weighs as much as a
thousand small shapes."""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Callable, Hashable, Optional

MB = 1 << 20


class Cache:
    """{key: value}, at most `limit` bytes by `weigh(key, value)`. The entry
    put last is always kept, however much it weighs.

    Two threads may use a cache at the same time. The window's thread
    draws every frame from the caches, and the background thread
    (editor/working.py) draws a file's preview and reads a picture from
    the same caches. `get`, `put` and `clear` each change the entries and
    the size in several steps, so each holds the lock during those steps.
    The lock is never held while a value is computed or weighed. Two
    threads may therefore compute the same value at the same time, and
    the second `put` replaces the result of the first."""

    def __init__(self, limit: int, weigh: Callable[[Hashable, object], int]):
        self.limit, self.weigh = limit, weigh
        self.entries: "OrderedDict[Hashable, tuple]" = OrderedDict()   # key: (value, weight)
        self.size = 0
        self.lock = threading.Lock()

    def get(self, key) -> Optional[object]:
        with self.lock:
            got = self.entries.get(key)
            if got is None:
                return None
            self.entries.move_to_end(key)
            return got[0]

    def put(self, key, value):
        """Keep `value` against `key`, forgetting the least recently used
        entries while the cache is over its limit. Returns `value`."""
        weight = self.weigh(key, value)
        with self.lock:
            old = self.entries.pop(key, None)
            if old is not None:
                self.size -= old[1]
            self.entries[key] = (value, weight)
            self.size += weight
            while self.size > self.limit and len(self.entries) > 1:
                _key, (_value, w) = self.entries.popitem(last=False)
                self.size -= w
        return value

    def __len__(self) -> int:
        return len(self.entries)

    def __contains__(self, key) -> bool:
        return key in self.entries

    def clear(self) -> None:
        with self.lock:
            self.entries.clear()
            self.size = 0


class Remembered:
    """A function of one argument whose results are kept in a `Cache`. The
    results are therefore forgotten by their weight in bytes, not by their
    number. `functools.lru_cache` counts entries, and a few hundred large
    drawings take hundreds of megabytes. Several functions may share the
    same cache. Each function gives the weight of its own results in
    bytes (`weigh(result)`)."""

    def __init__(self, fn: Callable, cache: Cache, weigh: Callable[[object], int]):
        self.fn, self.cache, self.weigh = fn, cache, weigh
        self.__doc__, self.__name__ = fn.__doc__, fn.__name__

    def __call__(self, arg):
        key = (self, arg)
        got = self.cache.get(key)
        if got is None:
            got = self.cache.put(key, self.fn(arg))
        return got


def shared_cache(limit: int) -> Cache:
    """A cache for the results of `remembered` functions, limited to `limit` bytes in total."""
    return Cache(limit, lambda key, value: key[0].weigh(value))


def remembered(cache: Cache, weigh: Callable[[object], int]):
    """A decorator that keeps the function's results in `cache` (`Remembered`)."""
    def wrap(fn: Callable) -> Remembered:
        return Remembered(fn, cache, weigh)
    return wrap
