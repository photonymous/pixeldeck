"""Measure how fast this machine runs a small imitation of a test run, so
that `./check` can scale its time limits (PLAN.md, section 4.0).

The benchmark is a fixed batch of UNITS units of work. Before the tests
run, `./check` deals the batch out among as many processes as it will use
for the tests, the same way that the tests are dealt out. The processes
start, wait until all of them are ready, and then begin their work at the
same moment. The benchmark measures three times:

- The startup time: how long a process takes from its start until it is
  ready to work. The result is the median of the processes' startup times.
- The unit time: how long one unit of work takes in a process while all
  the processes are working. The result is the median of the processes'
  unit times.
- The work time: how long the slowest process takes over its share of the
  batch. A machine with more or faster cores finishes sooner.

`./check` uses two ratios, each of this machine to the reference machine:

- The unit time scales the limit for a single test.
- The batch time scales a tier's limit. The batch time is the startup
  time plus the work time: the time of a small test run.

Two files keep the results:

- `devtools/bench.json` is tracked by Git. It holds the reference: the
  machine on which the time limits were set, its number of processes, and
  its median unit time and median batch time. These numbers are fixed.
  They change only when `--reference` is run, so `./check` never changes
  the tracked file.
- `check.bench`, beside `check` and kept out of the repository, holds this
  machine's last five results for each number of processes. `./check`
  compares their medians with the reference.

The workload is frozen, because results can only be compared if every
machine ran the same code. A change to `work()` or `UNITS` must also raise
`VERSION`, which discards every stored result and the reference.
`tests/unit/test_bench.py` checks the workload's checksum to catch an
accidental change.

A machine is identified by a hash of its operating system's machine ID.
Neither file holds a host name or a user name.

    python3 devtools/bench.py                 Measure this machine once and print the result.
    python3 devtools/bench.py -j N            The same, with N processes at once.
    python3 devtools/bench.py --reference N   Make this machine, at N processes, the reference: the
                                              medians of its last five results in check.bench go
                                              into devtools/bench.json. Missing results are measured
                                              first.

The workload uses only the standard library, so that the benchmark
processes start quickly (`-I -S`).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import statistics
import struct
import subprocess
import shutil
import sys
import tempfile
import time
import zlib
from typing import Dict, List, Optional, Tuple

VERSION = 3               # Raise this whenever work(), UNITS or what is measured changes.
UNITS = 128               # Units of work in the batch, dealt out among the processes
KEEP = 5                  # Results kept for each machine and number of processes
SPREAD_WARNING = 0.10     # Warn when the kept results typically differ from their median by more than this fraction.
WAIT_LIMIT = 30           # Seconds that a process waits for the others before it gives up
HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "bench.json")                          # the reference, tracked
LOCAL = os.path.join(os.path.dirname(HERE), "check.bench")       # this machine's results, not tracked


class _Point:
    __slots__ = ("x", "y")

    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


def work() -> int:
    """Do one unit of work and return a checksum of its results. A unit
    mixes the kinds of work that Pixel Deck does."""
    total = 0

    # Blend pixels into a bytearray, as the drawing code does.
    w, h = 80, 60
    dst = bytearray(w * h * 4)
    for y in range(h):
        row = y * w * 4
        for x in range(w):
            i = row + 4 * x
            a = (x * 4 + y) & 255
            dst[i] = (dst[i] * (255 - a) + 200 * a) // 255
            dst[i + 1] = (x * y) & 255
            dst[i + 2] = (dst[i + 2] + a) & 255
            dst[i + 3] = 255
    total += sum(dst)

    # Rotate points, as rotated objects are drawn. The floating-point
    # results stay out of the checksum because they can differ in the last
    # bit between systems.
    acc = 0.0
    for k in range(1000):
        t = k * 0.00628
        c, s = math.cos(t), math.sin(t)
        acc += math.floor(37.5 * c - 12.25 * s) + math.floor(37.5 * s + 12.25 * c)

    # Compress and decompress, as PNG files are written and read. The
    # compressed size stays out of the checksum because it depends on the
    # zlib library that Python was built with.
    packed = zlib.compress(bytes(dst) * 2, 6)
    total += len(zlib.decompress(packed))

    # Translate, slice, join and search byte strings.
    data = bytes(dst)
    table = bytes((i * 7) & 255 for i in range(256))
    mapped = data.translate(table)
    rows = [mapped[i:i + 256] for i in range(0, len(mapped), 256)]
    joined = b"".join(reversed(rows))
    total += joined.count(b"\x00") + joined.find(b"\xff\xff")

    # Fill a dictionary with tuple keys, and sort its items.
    cache: Dict[tuple, int] = {}
    for i in range(2500):
        key = (i % 97, i % 13, i & 7)
        cache[key] = cache.get(key, 0) + i
    total += sum(v for _, v in sorted(cache.items())[:50])

    # Create and sort small objects.
    points = [_Point(i, i * 3 % 17) for i in range(1250)]
    points.sort(key=lambda p: (p.y, -p.x))
    total += points[0].x + points[-1].x

    # Pack and unpack binary records, as file formats are read and written.
    packed_ints = struct.pack(">200I", *range(0, 200000, 1000))
    total += sum(struct.unpack(">200I", packed_ints))
    return total


def _worker(k: int, jobs: int, go: str) -> None:
    """Do the share of the batch that belongs to process k of `jobs`: units
    k, k + jobs, k + 2 * jobs and so on.

    First print the time at which this process was ready. Then wait until
    the file `go` exists, which tells every process to begin. The wait is
    a busy loop, not a sleep: processes that sleep and then wake at the
    same moment start on a few crowded cores, and their work is measured
    as much slower than it is.

    Afterward print the median time of one unit and the time of the entire
    share, both in milliseconds. The first unit is a warm-up and is not
    counted in the median, unless it is the only unit."""
    print(time.time(), flush=True)
    give_up = time.time() + WAIT_LIMIT
    while not os.path.exists(go):
        if time.time() > give_up:
            sys.exit("the other benchmark processes did not become ready")
    begin = time.perf_counter()
    times = []
    for _ in range(k, UNITS, jobs):
        start = time.perf_counter()
        work()
        times.append((time.perf_counter() - start) * 1000)
    share = (time.perf_counter() - begin) * 1000
    if times:
        print(statistics.median(times[1:] or times), share, flush=True)


def measure(jobs: int) -> Dict[str, float]:
    """Deal the batch out among `jobs` processes and return the startup
    time, the unit time and the work time, in milliseconds.

    A process's startup time is measured between two clocks, this
    process's and its own, so it uses the time of day (`time.time`). The
    other times are measured inside one process with the precise clock."""
    jobs = max(1, jobs)
    folder = tempfile.mkdtemp(prefix="pixeldeck-bench-")
    go = os.path.join(folder, "go")
    procs = []
    try:
        started = []
        for k in range(jobs):
            started.append(time.time())
            procs.append(subprocess.Popen(
                [sys.executable, "-I", "-S", os.path.abspath(__file__), "--work", str(k), str(jobs), go],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        startups = []
        for proc, at in zip(procs, started):
            line = proc.stdout.readline()
            if not line.strip():
                raise RuntimeError(f"a benchmark process failed: {proc.stderr.read().strip()}")
            startups.append((float(line) - at) * 1000)
        open(go, "w").close()                 # Every process is ready: begin.
        units, shares = [], []
        for proc in procs:
            out, err = proc.communicate()
            if proc.returncode != 0:
                raise RuntimeError(f"a benchmark process failed: {err.strip()}")
            if out.strip():
                unit, share = out.split()
                units.append(float(unit))
                shares.append(float(share))
        return {"startup_ms": statistics.median(startups), "unit_ms": statistics.median(units),
                "work_ms": max(shares)}
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        shutil.rmtree(folder, ignore_errors=True)


def _raw_machine_id() -> bytes:
    """The operating system's own ID for this machine."""
    for path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(path, "rb") as fp:
                got = fp.read().strip()
            if got:
                return got
        except OSError:
            pass
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                return str(winreg.QueryValueEx(key, "MachineGuid")[0]).encode()
        except OSError:
            pass
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
                                 capture_output=True, text=True, timeout=5).stdout
            for line in out.splitlines():
                if "IOPlatformUUID" in line:
                    return line.split("=")[-1].strip().strip('"').encode()
        except (OSError, subprocess.SubprocessError):
            pass
    import uuid
    return str(uuid.getnode()).encode()


def machine_id() -> str:
    """A short ID for this machine: a hash of the operating system's
    machine ID, so that the stored ID reveals nothing about the machine."""
    return hashlib.sha256(b"pixeldeck bench " + _raw_machine_id()).hexdigest()[:12]


def _cpu_model() -> str:
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fp:
            for line in fp:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    if sys.platform == "darwin":
        try:
            return subprocess.run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                                  capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return platform.processor() or platform.machine()


def describe() -> Dict[str, object]:
    """What is stored about this machine besides its results."""
    return {"cpu": _cpu_model(), "cpus": os.cpu_count() or 1,
            "system": platform.system(), "python": platform.python_version()}


def read(path: str) -> dict:
    """A results file as a dictionary, or an empty one if the file is
    missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load(path: str = LOCAL) -> dict:
    """This machine's stored results. Results of an older workload version
    are discarded."""
    data = read(path)
    if data.get("version") != VERSION:
        data = {"machines": {}}
    data["version"] = VERSION
    data.setdefault("machines", {})
    return data


def save(data: dict, path: str = LOCAL) -> None:
    """Write the results, replacing the file in one step."""
    part = path + ".part"
    with open(part, "w", encoding="utf-8", newline="\n") as fp:
        json.dump(data, fp, indent=1, sort_keys=True)
        fp.write("\n")
    os.replace(part, path)


TIMES = ("startup_ms", "unit_ms", "work_ms")


def record(data: dict, machine: str, info: Dict[str, object], jobs: int, got: Dict[str, float],
           label: Optional[str] = None) -> Dict[str, List[float]]:
    """Add the result `got` for `machine` at `jobs` processes, keep only
    the last KEEP results, and return them: for each of TIMES, a list with
    the oldest result first."""
    entry = data["machines"].setdefault(machine, {})
    entry.update(info)
    if label:
        entry["label"] = label
    kept = entry.setdefault("runs", {}).setdefault(str(jobs), {})
    for name in TIMES:
        kept[name] = (kept.get(name, []) + [round(got[name], 3)])[-KEEP:]
    return kept


def results(data: dict, machine: str, jobs: int) -> Dict[str, List[float]]:
    """The kept results of `machine` at `jobs` processes, or an empty
    dictionary if there are none."""
    return dict(data["machines"].get(machine, {}).get("runs", {}).get(str(jobs), {}))


def batches(kept: Dict[str, List[float]]) -> List[float]:
    """The batch time of each kept result: its startup time plus its work
    time."""
    return [startup + work for startup, work in zip(kept["startup_ms"], kept["work_ms"])]


def frozen(data: dict, machine: str, jobs: int, info: Dict[str, object]) -> Dict[str, object]:
    """The reference that `--reference` writes: the version, and the
    machine, its description, its number of processes, and the medians of
    its unit times and batch times at that number."""
    kept = results(data, machine, jobs)
    ref = dict(info, machine=machine, jobs=jobs, unit_ms=round(statistics.median(kept["unit_ms"]), 3),
               batch_ms=round(statistics.median(batches(kept)), 3))
    return {"version": VERSION, "reference": ref}


def reference(data: Optional[dict] = None) -> Optional[Tuple[int, float, float]]:
    """The reference machine's number of processes, its median unit time
    and its median batch time, from `data` (by default, read from FILE).
    None if there is no reference for this version of the workload."""
    data = read(FILE) if data is None else data
    ref = data.get("reference") or {}
    if data.get("version") != VERSION:
        return None
    try:
        return int(ref["jobs"]), float(ref["unit_ms"]), float(ref["batch_ms"])
    except (KeyError, TypeError, ValueError):
        return None


def median(kept: List[float]) -> float:
    return statistics.median(kept)


def spread(kept: List[float]) -> float:
    """How much the results vary: the median distance of a result from the
    median, as a fraction of the median. A single outlier does not change
    the median, so it does not raise the spread either."""
    if len(kept) < 2:
        return 0.0
    mid = statistics.median(kept)
    return statistics.median(abs(ms - mid) for ms in kept) / mid


def main(args: List[str]) -> int:
    if len(args) == 4 and args[0] == "--work":
        _worker(int(args[1]), int(args[2]), args[3])
        return 0
    if len(args) == 2 and args[0] == "--reference":
        jobs, me = int(args[1]), machine_id()
        data = load()
        while len(results(data, me, jobs).get("unit_ms", [])) < KEEP:
            record(data, me, describe(), jobs, measure(jobs))
        save(data)
        save(frozen(data, me, jobs, describe()), FILE)
        _jobs, unit, batch = reference()
        print(f"The reference is now machine {me} at {jobs} processes: unit {unit:.3f} ms, batch {batch:.3f} ms.")
        return 0
    jobs = 1
    if len(args) == 2 and args[0] == "-j":
        jobs = int(args[1])
    elif args:
        print(__doc__)
        return 2
    got = measure(jobs)
    print(f"machine {machine_id()}: startup {got['startup_ms']:.1f} ms, unit {got['unit_ms']:.2f} ms, "
          f"work {got['work_ms']:.1f} ms at {jobs} processes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
