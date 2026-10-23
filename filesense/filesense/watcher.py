"""Polling folder watcher. A file is only touched once it has been unchanged across two consecutive scans,
so half-downloaded or still-being-copied files are left alone. (Pure stdlib: works the same on every OS.)"""
import threading
import time

from .executor import apply_plan
from .planner import build_plan, walk


class Watcher:
    def __init__(self, source, target, config, journal, *, recursive=False, clock=time.time):
        self.source, self.target, self.config, self.journal = source, target, config, journal
        self.recursive, self.clock = recursive, clock
        self._seen = {}

    def scan(self):
        """One cycle. Returns the RunResult if something was organized, else None."""
        current = {path: (st.st_size, st.st_mtime_ns)
                   for path, st, kind in walk(self.source, self.target, self.recursive) if kind == "file"}
        stable = {path for path, signature in current.items() if self._seen.get(path) == signature}
        self._seen = current
        if not stable:
            return None
        plan = build_plan(self.source, self.target, self.config, recursive=self.recursive,
                          now=self.clock(), only=stable)
        if not plan.actionable:
            return None
        return apply_plan(plan, self.journal, mode="watch")

    def run(self, interval=5.0, stop=None, on_result=None):
        stop = stop or threading.Event()
        while not stop.is_set():
            result = self.scan()
            if result and on_result:
                on_result(result)
            stop.wait(interval)
