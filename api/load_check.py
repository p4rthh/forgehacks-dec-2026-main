"""Send many checks at once to the check service, and say what came of it (#111).

    python -m api.load_check                every kind of file, 1, 3, 10 and 30 at once (about 20 minutes)
    python -m api.load_check --quick        the same steps with instant readers, for a first look

It starts the service itself, in a process of its own, with stand-in readers that take the
time a live reading takes (4 to 12 s, sometimes 30 s, sometimes an error). No model is
called, nothing is sent off this machine, and every file is invented. Exit code 1 if a
visitor got a broken connection or an answer that is not one of ours, or something was
left behind.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread, active_count
from time import monotonic, sleep
from urllib.error import URLError

from api.formats import FACT_NAMES
from api.upload_folder import LOCK_NAME

REPO_ROOT = Path(__file__).resolve().parent.parent
PATH = "/api/checks"
LEVELS = (1, 3, 10, 30)
KINDS = ("small PDF", "20 page PDF", "50 MP photo", "HEIC photo", "mixed")
# What a visitor may be told when the readers are stand-ins that sometimes fail.
OUR_ANSWERS = frozenset({"ok", "service_busy", "reader_failed", "timeout"})
BOUNDARY = "samedeal-load"
LINES = (
    "Employment contract (invented, for a load test)",
    "The Employee is engaged as Electrician.",
    "The basic wage is AED 1,800 per month.",
    "Normal working time is 8 hours per day.",
    "The Employee has 1 day off per week.",
    "This contract runs for 24 months.",
)


# --- the invented files ------------------------------------------------------------------

def _pages(count: int, width: float = 595, height: float = 842):
    import pymupdf

    document = pymupdf.open()
    for number in range(1, count + 1):
        page = document.new_page(width=width, height=height)
        # Off white, as paper in a photo is; a pure white picture looks like glare.
        page.draw_rect(page.rect, color=None, fill=(0.91, 0.9, 0.88))
        for row, line in enumerate(LINES):
            page.insert_text((56, 90 + 28 * row), line, fontsize=15)
        if number == count:
            page.insert_text((56, 320), "Signature of the Employer: ______________", fontsize=15)
            page.insert_text((56, 350), "Signature of the Employee: ______________", fontsize=15)
        page.insert_text((270, height - 30), f"Page {number} of {count}", fontsize=10)
    return document


def _photo(scale: float):
    from PIL import Image
    import pymupdf

    with _pages(1, 612, 816) as document:
        pix = document[0].get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)


def _grain(image, amount: int, seed: int = 1):
    """The speckle of a camera or a scanner, so a file is as large as a real one."""
    from PIL import Image, ImageChops

    side = 509
    tile = Image.frombytes("L", (side, side), random.Random(seed).randbytes(side * side))
    tile = tile.point(lambda value: value * 2 * amount // 255)
    speckle = Image.new("L", image.size)
    for left in range(0, image.width, side):
        for top in range(0, image.height, side):
            speckle.paste(tile, (left, top))
    return ImageChops.add(image, Image.merge("RGB", (speckle,) * 3), offset=-amount)


def _jpeg(image, quality: int) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def _scan(count: int) -> bytes:
    """A PDF of scanned pages: one grainy picture on each."""
    import pymupdf

    with _pages(count) as drawn, pymupdf.open() as document:
        for number, page in enumerate(drawn):
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
            from PIL import Image

            picture = _grain(Image.frombytes("RGB", [pix.width, pix.height], pix.samples), 9, number)
            sheet = document.new_page(width=page.rect.width, height=page.rect.height)
            sheet.insert_image(sheet.rect, stream=_jpeg(picture, 70))
        return document.tobytes(garbage=4, deflate=True)


def make_files(kinds: tuple[str, ...]) -> dict[str, tuple[str, bytes]]:
    """A name and contents for each kind asked for."""
    made: dict[str, tuple[str, bytes]] = {}
    for kind in kinds:
        if kind == "small PDF":
            with _pages(1) as document:
                made[kind] = ("contract.pdf", document.tobytes(garbage=4, deflate=True))
        elif kind == "20 page PDF":
            made[kind] = ("contract.pdf", _scan(20))
        elif kind == "50 MP photo":
            made[kind] = ("contract.jpg", _jpeg(_grain(_photo(10), 9), 85))  # 6120 by 8160, under 10 MB
        elif kind == "HEIC photo":
            import pillow_heif

            pillow_heif.register_heif_opener()
            buffer = io.BytesIO()
            _grain(_photo(4.94), 9).save(buffer, format="HEIF", quality=75)  # about 12 MP, as a phone takes
            made[kind] = ("contract.heic", buffer.getvalue())
    return made


def form(filename: str, contents: bytes) -> bytes:
    def part(head: str, value: bytes) -> bytes:
        return f"--{BOUNDARY}\r\nContent-Disposition: form-data; {head}\r\n\r\n".encode() + value + b"\r\n"

    return (part('name="promise_text"', LINES[2].encode())
            + part(f'name="contract_file"; filename="{filename}"', contents)
            + f"--{BOUNDARY}--\r\n".encode())


# --- the service under load --------------------------------------------------------------

def reading() -> dict:
    facts = []
    for name in FACT_NAMES:
        read = name == "basic_pay"
        facts.append({
            "fact": name, "status": "read" if read else "not_stated", "value": 1800 if read else None,
            "unit": "AED/month" if read else None, "source_text": LINES[2] if read else None,
            "page": 1 if read else None, "reading_a": 1800 if read else None, "reading_b": 1800 if read else None,
        })
    return {
        "language_hint": "en", "page_count": 1, "model_a": "load:a", "model_b": "load:b",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []}, "facts": facts, "notes": [],
    }


def serve(pace: float, seed: int) -> None:
    """The service with slow stand-in readers. It prints its port, then answers one line for each asked."""
    from api.check_server import CheckServer
    from api.limits import limits_from_env
    from api.reading_service import CheckReaders

    chance, lock = random.Random(seed), Lock()
    started = 0

    def take_time() -> None:
        nonlocal started
        with lock:
            started += 1
            roll, usual = chance.random(), chance.uniform(4, 12)
        sleep(pace * (30 if roll < 0.1 else usual))
        if 0.1 <= roll < 0.15:
            raise URLError("a stand-in reader failed")
        if 0.15 <= roll < 0.2:
            raise TimeoutError

    def read(*args, **kwargs) -> dict:
        take_time()
        return reading()

    limits = limits_from_env(os.environ)
    server = CheckServer(("127.0.0.1", 0), CheckReaders(read, read, invented=True), frozenset(), limits=limits)
    serving = Thread(target=server.serve_forever, daemon=True)
    serving.start()
    print(server.server_port, flush=True)
    for _ in sys.stdin:  # until the load command closes it
        # Anything in the temporary folder but the service's own lock is something left behind.
        files = [path.name for path in Path(os.environ["TMPDIR"]).rglob("*") if path.is_file() and path.name != LOCK_NAME]
        taken = limits.concurrent_checks - server.check_slots._value
        print(json.dumps({"threads": active_count(), "files": files, "places_taken": taken, "readings": started}),
              flush=True)
    server.shutdown()
    server.server_close()


class Service:
    def __init__(self, pace: float, max_checks: int, seed: int, temporary: str) -> None:
        environ = {
            **os.environ, "TMPDIR": temporary, "TEMP": temporary, "TMP": temporary, "PYTHONPATH": str(REPO_ROOT),
            "SAMEDEAL_MAX_CHECKS": str(max_checks),
            # Every visitor here has one address; the per-visitor limit is not what is measured.
            "SAMEDEAL_VISITOR_LIMIT": "999999",
        }
        self.errors = Path(temporary).parent / "service-errors.txt"
        with self.errors.open("wb") as errors:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "api.load_check", "--serve", "--pace", str(pace), "--seed", str(seed)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, cwd=REPO_ROOT, env=environ, text=True,
            )
        line = self.process.stdout.readline()
        if not line.strip().isdigit():
            raise RuntimeError(f"the service did not start: {self.errors.read_text(errors='replace')[-2000:]}")
        self.port = int(line)

    def stats(self) -> dict:
        self.process.stdin.write("stats\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def settled(self) -> dict:
        """The state once nothing is being worked on, or after a minute and a half."""
        until = monotonic() + 90
        while True:
            sleep(0.2)
            stats = self.stats()
            if (not stats["places_taken"] and not stats["files"]) or monotonic() > until:
                return stats

    def close(self) -> None:
        self.process.stdin.close()
        try:
            self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()


# --- memory, measured from outside -------------------------------------------------------

def _processes() -> dict[int, tuple[int, int]]:
    """Every process: its parent and the memory it holds, in bytes."""
    found: dict[int, tuple[int, int]] = {}
    if os.name != "nt":
        page = os.sysconf("SC_PAGE_SIZE")
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                parent = int((folder / "stat").read_text().rsplit(")", 1)[1].split()[1])
                found[int(folder.name)] = (parent, int((folder / "statm").read_text().split()[1]) * page)
            except (OSError, ValueError, IndexError):
                pass  # it ended while we looked
        return found

    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
            ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
            ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
            ("name", wintypes.WCHAR * 260),
        ]

    class Memory(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "peak_working", "working", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile",
                "peak_pagefile",
            )
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)  # every process
    entry = Entry(size=ctypes.sizeof(Entry))
    more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        held = 0
        handle = kernel.OpenProcess(0x1000, False, entry.pid)  # may ask how much it holds
        if handle:
            memory = Memory(size=ctypes.sizeof(Memory))
            if kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.size):
                held = memory.working
            kernel.CloseHandle(handle)
        found[entry.pid] = (entry.parent, held)
        more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    kernel.CloseHandle(snapshot)
    return found


def tree_memory(root: int) -> int:
    """Bytes held by a process and everything it started, as the PDF and photo helpers."""
    processes = _processes()
    tree = {root}
    while True:
        more = {pid for pid, (parent, _) in processes.items() if parent in tree} - tree
        if not more:
            return sum(processes[pid][1] for pid in tree if pid in processes)
        tree |= more


class Peak:
    def __init__(self, pid: int) -> None:
        self.pid, self.bytes, self._stop = pid, 0, Event()
        self._thread = Thread(target=self._watch, daemon=True)

    def _watch(self) -> None:
        while not self._stop.is_set():
            self.bytes = max(self.bytes, tree_memory(self.pid))
            self._stop.wait(0.1)

    def __enter__(self) -> "Peak":
        self._thread.start()
        return self

    def __exit__(self, *details: object) -> None:
        self._stop.set()
        self._thread.join()


# --- the visitors ------------------------------------------------------------------------

def _send(port: int, body: bytes) -> HTTPConnection:
    connection = HTTPConnection("127.0.0.1", port, timeout=200)
    connection.request("POST", PATH, body=body, headers={"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"})
    return connection


def visit(port: int, body: bytes) -> tuple[str, float]:
    """What one visitor was told, and after how many seconds."""
    started = monotonic()
    try:
        connection = _send(port, body)
        try:
            response = connection.getresponse()
            answer = json.loads(response.read())
        finally:
            connection.close()
        outcome = "ok" if response.status == 200 else str(answer["error"])
    except (OSError, HTTPException) as error:
        outcome = f"broken connection ({type(error).__name__})"
    except (ValueError, KeyError, TypeError):
        outcome = "not one of our answers"
    return outcome, monotonic() - started


def crowd(service: Service, bodies: list[bytes]) -> dict:
    """These visitors all at once."""
    with Peak(service.process.pid) as peak, ThreadPoolExecutor(len(bodies)) as visitors:
        answers = list(visitors.map(lambda body: visit(service.port, body), bodies))
        after = service.settled()
    waits = lambda wanted: sorted(seconds for outcome, seconds in answers if outcome == wanted)
    return {
        "answers": Counter(outcome for outcome, _ in answers), "served": waits("ok"), "busy": waits("service_busy"),
        "peak": peak.bytes, "after": after,
    }


def walk_away(service: Service, body: bytes, places: int) -> tuple[float | None, int, str | None]:
    """Fill every place, close the page while the readings run, and time until the places are free.

    The seconds, the readings started after the visitors had gone, and what went wrong if anything.
    """
    before = service.stats()["readings"]
    connections = [_send(service.port, body) for _ in range(places)]
    until = monotonic() + 90
    while service.stats()["readings"] < before + places:
        if monotonic() > until:
            for connection in connections:
                connection.close()
            return None, 0, "not every place started a reading"
        sleep(0.05)
    at_leaving = service.stats()["readings"]
    left = monotonic()
    for connection in connections:
        connection.close()
    while service.stats()["places_taken"]:
        if monotonic() > left + 90:
            return None, 0, "a place was still taken 90 s after the visitors had gone"
        sleep(0.05)
    seconds = monotonic() - left
    after = service.stats()["readings"] - at_leaving
    return seconds, after, f"{after} readings started for visitors who had gone" if after else None


# --- the report --------------------------------------------------------------------------

def _seconds(waits: list[float]) -> str:
    return f"{waits[len(waits) // 2]:.1f} / {waits[-1]:.1f}" if waits else "-"


def _megabytes(amount: int) -> str:
    return f"{amount / 1024 / 1024:.0f}"


def problems(row: str, result: dict) -> list[str]:
    found = [f"{row}: {count} x {outcome}" for outcome, count in result["answers"].items() if outcome not in OUR_ANSWERS]
    if result["after"]["files"]:
        found.append(f"{row}: left behind {result['after']['files'][:5]}")
    if result["after"]["places_taken"]:
        found.append(f"{row}: {result['after']['places_taken']} places still taken")
    return found


def run(options: argparse.Namespace, say=print) -> list[str]:
    kinds = tuple(options.kinds.split(",")) if options.kinds else KINDS
    levels = tuple(int(level) for level in options.levels.split(","))
    made = make_files(tuple(kind for kind in (KINDS if "mixed" in kinds else kinds) if kind != "mixed"))
    bodies = {kind: form(*file) for kind, file in made.items()}
    say("Files: " + ", ".join(f"{kind} {len(body) / 1024 / 1024:.1f} MB" for kind, body in bodies.items()))
    wrong: list[str] = []
    with TemporaryDirectory(prefix="load-") as folder:
        temporary = Path(folder) / "tmp"
        temporary.mkdir()
        service = Service(options.pace, options.max_checks, options.seed, str(temporary))
        try:
            idle = service.stats()
            say(f"{options.max_checks} places. Idle: {_megabytes(tree_memory(service.process.pid))} MB, "
                f"{idle['threads']} threads.")
            say("")
            say("| File | At once | Answers | Served: median / longest s | Told busy: median / longest s | "
                "Peak MB | Threads after |")
            say("| --- | --- | --- | --- | --- | --- | --- |")
            for kind in kinds:
                for level in levels:
                    mix = list(bodies.values()) if kind == "mixed" else [bodies[kind]]
                    result = crowd(service, [mix[number % len(mix)] for number in range(level)])
                    answers = ", ".join(f"{count} {outcome}" for outcome, count in sorted(result["answers"].items()))
                    say(f"| {kind} | {level} | {answers} | {_seconds(result['served'])} | "
                        f"{_seconds(result['busy'])} | {_megabytes(result['peak'])} | {result['after']['threads']} |")
                    wrong += problems(f"{kind}, {level} at once", result)
            if options.walk_away:
                freed, after, fault = walk_away(service, next(iter(bodies.values())), options.max_checks)
                say("")
                say("Visitors closed the page while every place was reading: " + (
                    fault if freed is None else
                    f"free again after {freed:.1f} s, {after} readings started after they left") + ".")
                if fault:
                    wrong.append(f"walk away: {fault}")
        finally:
            service.close()
        if options.soak:
            wrong += soak(options, bodies, temporary, say)
        errors = service.errors.read_text(errors="replace")
        if "Traceback" in errors:
            wrong.append("the service printed a traceback")
    return wrong


def soak(options: argparse.Namespace, bodies: dict[str, bytes], temporary: Path, say=print) -> list[str]:
    """Many checks one after another on a fresh service with instant readers: does memory come back?"""
    service = Service(0, options.max_checks, options.seed, str(temporary))
    try:
        mix, answers, held = list(bodies.values()), Counter(), []
        held.append(tree_memory(service.process.pid))
        with ThreadPoolExecutor(options.max_checks) as visitors:
            for start in range(0, options.soak, 50):
                numbers = range(start, min(start + 50, options.soak))
                answers.update(outcome for outcome, _ in visitors.map(
                    lambda number: visit(service.port, mix[number % len(mix)]), numbers))
                service.settled()
                held.append(tree_memory(service.process.pid))
        after = service.settled()
    finally:
        service.close()
    say("")
    say(f"{options.soak} checks, {options.max_checks} at once: "
        + ", ".join(f"{count} {outcome}" for outcome, count in sorted(answers.items()))
        + f". Memory at rest, at the start and after every 50: {', '.join(map(_megabytes, held))} MB. "
        + f"Threads: {after['threads']}. Temporary files left: {len(after['files'])}.")
    return problems("the long run", {"answers": answers, "after": after})


def container_limits() -> str | None:
    """What a Linux container was given and the most it held, load command included. None elsewhere."""
    try:
        cgroup = Path("/sys/fs/cgroup")
        quota, period = (cgroup / "cpu.max").read_text().split()
        allowed, peak = (cgroup / "memory.max").read_text().strip(), (cgroup / "memory.peak").read_text()
        if "max" in (quota, allowed):
            return None
        return (f"In a container with {int(quota) / int(period):g} processors and {_megabytes(int(allowed))} MB: "
                f"the most held, load command included, was {_megabytes(int(peak))} MB.")
    except (OSError, ValueError):
        return None


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="instant readers and fewer checks")
    parser.add_argument("--max-checks", type=int, default=3, help="places in the service (default 3, as deployed)")
    parser.add_argument("--levels", default=",".join(map(str, LEVELS)), help="how many at once, comma-separated")
    parser.add_argument("--kinds", default="", help=f"comma-separated, from: {', '.join(KINDS)}")
    parser.add_argument("--soak", type=int, default=200, help="checks in the long memory run; 0 leaves it out")
    parser.add_argument("--pace", type=float, default=1.0, help="multiplies the readers' times; 0 is instant")
    parser.add_argument("--seed", type=int, default=111)
    parser.add_argument("--no-walk-away", dest="walk_away", action="store_false")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args(arguments)
    if options.serve:
        serve(options.pace, options.seed)
        return 0
    if options.quick:
        options.pace, options.soak = 0.05, min(options.soak, 30)
    wrong = run(options, say=lambda line: print(line, flush=True))
    if within := container_limits():
        print(within)
    print()
    print("Nothing wrong found." if not wrong else "Wrong:\n" + "\n".join(f"- {line}" for line in wrong))
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
