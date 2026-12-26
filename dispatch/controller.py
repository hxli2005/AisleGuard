"""Pipe protocol for the policy process. No filesystem, environment object or seed in requests."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from .adapter import public


class Controller:
    def __init__(self, method):
        self.method = method
        self.reserved = set()
        self.clock, self.last_task = None, -1

    def __enter__(self):
        self.root = tempfile.TemporaryDirectory()
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                str(Path(__file__).with_name("policy.py").resolve()),
                self.method,
            ],
            cwd=self.root.name,
            env={},
            stdin=-1,
            stdout=-1,
            text=True,
            bufsize=1,
        )
        return self

    def __exit__(self, *exc):
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.proc.wait(timeout=5)
        self.root.cleanup()
        if self.proc.returncode and exc[0] is None:
            raise RuntimeError("controller failed")

    def observe(self, previous):
        if previous is not None:
            self.reserved.add(previous)

    def act(self, trial, obs):
        ctx = public(trial.env, obs)
        # No batching, stable task order. A new round may share the previous
        # timestamp, but repeats an older pending task. Audit against actual events.
        if ctx["sim_time_s"] != self.clock or ctx["task_id"] <= self.last_task:
            self.reserved.clear()
        self.clock, self.last_task = ctx["sim_time_s"], ctx["task_id"]
        view = {
            "candidates": ctx["candidates"],
            "budget": trial.limit,
            "reserved": sorted(self.reserved),
        }
        message = view
        while True:
            print(json.dumps(message, allow_nan=False), file=self.proc.stdin, flush=True)
            item, number = json.loads(self.proc.stdout.readline())
            if not isinstance(item, list):
                return item, number
            message = trial.compare(item, number)
