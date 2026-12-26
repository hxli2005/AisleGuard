"""Real Chrome acceptance through a pinned Playwright CLI and a disposable loopback server."""

import json, os, re, subprocess, threading
from pathlib import Path
from .server import Handler, ThreadingHTTPServer
from .storage import atomic


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = Path.cwd()
    (root / "output/playwright").mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ, npm_config_cache=str(root / ".cache/npm"), npm_config_update_notifier="false"
    )

    def cli(*args):
        result = subprocess.run(
            [
                "npx",
                "--yes",
                "--package",
                "@playwright/cli@0.1.27",
                "playwright-cli",
                f"-s=ag{server.server_port}",
                *args,
            ],
            text=True,
            capture_output=True,
            env=env,
            timeout=120,
        )
        if result.returncode or "### Error" in result.stdout:
            raise RuntimeError((result.stdout + result.stderr)[:800])
        return result.stdout

    try:
        cli("open", f"http://127.0.0.1:{server.server_port}/index.html")
        result = cli("run-code", "--filename=tests/browser.js")
        payload = json.loads(re.search(r"### Result\s*(\{.*\})", result)[1])
        if payload["status"] != "browser_pass":
            raise ValueError("browser failed")
        print(payload)
        atomic("reports/browser.json", payload)
    finally:
        server.shutdown()
        server.server_close()
        cli("close")


if __name__ == "__main__":
    main()
