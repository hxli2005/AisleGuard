"""Pipe protocol for the policy process. No filesystem, environment object or seed in requests."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from .adapter import public


class Controller:
    def __init__(self, method):
        self.method = method

    def __enter__(self):
        self.root = tempfile.TemporaryDirectory()
        self.proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-B", str(Path(__file__).with_name("policy.py").resolve()), self.method],
            cwd=self.root.name, env={}, stdin=-1, stdout=-1, text=True, bufsize=1,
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
        self.previous = previous

    def act(self, trial, obs):
        ctx = public(trial.env, obs)
        view = dict(candidates=ctx["candidates"], budget=trial.limit)
        message = view
        while True:
            print(json.dumps(message, allow_nan=False), file=self.proc.stdin, flush=True)
            item, number = json.loads(self.proc.stdout.readline())
            if not isinstance(item, list):
                return item, number
            message = trial.compare(item, number)
