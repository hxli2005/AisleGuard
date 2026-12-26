"""Exercise the loopback service and offline file in a disposable Playwright CLI process."""

import json
import os
import re
import subprocess
import threading
from pathlib import Path

from aisle.server import Handler, ThreadingHTTPServer

from .bench import atomic
from .records import REPORT


def main():
    root = Path.cwd()
    (root / ".cache/dispatch").mkdir(parents=True, exist_ok=True)
    (root / "output/playwright").mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}/"
    env = dict(os.environ, npm_config_cache=str(root / ".cache/npm"), npm_config_update_notifier="false")
    runner = [
        "npx",
        "--yes",
        "--package",
        "@playwright/cli@0.1.27",
        "playwright-cli",
        f"-s=dispatch{server.server_port}",
    ]

    def cli(*args):
        proc = subprocess.run(
            [*runner, *args], env=env, text=True, capture_output=True, timeout=180, check=False
        )
        if proc.returncode or "### Error" in proc.stdout:
            raise RuntimeError((proc.stdout + proc.stderr)[-2500:])
        return proc.stdout

    report = {}
    try:
        for name, url in (("loopback", origin), ("offline", (REPORT / "demo.html").resolve().as_uri())):
            if name == "offline":
                # Local-file navigation for this temporary test session only.
                env["PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS"] = "1"
            cli("open", url)
            try:
                cli("snapshot", "--filename=.cache/dispatch/browser-snapshot.yml")
                out = cli("run-code", "--filename=tests/dispatch_browser.js")
                result = json.loads(re.search(r"### Result\s*(\{.*\})", out)[1])
                if result["status"] != "pass":
                    raise ValueError(result)
                report[name] = result
            finally:
                cli("close")
        atomic(REPORT / "browser.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("Passed", {k: len(v["checks"]) for k, v in report.items()})
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
