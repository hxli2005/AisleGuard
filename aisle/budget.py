"""Read-only official CLI checks. No credential files, model call or billing mutation."""

import json
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path


def clean_env():
    return dict(
        HOME=str(Path.home()),
        PATH=os.environ["PATH"],
        LANG="en_US.UTF-8",
        AISLEGUARD_BUDGET_USD="0",
    )


def rate_limits(cwd):
    lines = queue.Queue()
    with subprocess.Popen(
        ["codex", "app-server", "--stdio"],
        cwd=cwd,
        env=clean_env(),
        stdin=-1,
        stdout=-1,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as proc:

        def read():
            for line in proc.stdout:
                lines.put(json.loads(line))

        threading.Thread(target=read, daemon=True).start()

        def send(**obj):
            print(json.dumps(obj), file=proc.stdin, flush=True)

        def until(n):
            end = time.monotonic() + 12
            while time.monotonic() < end:
                msg = lines.get(timeout=max(0, end - time.monotonic()))
                if msg.get("method") == "account/rateLimits/updated":
                    notifications.append(msg["params"]["rateLimits"])
                if msg.get("id") == n:
                    return msg.get("result", {})
            return {}

        notifications = []
        try:
            send(
                method="initialize",
                id=1,
                params={"clientInfo": dict(name="aisleguard", title="AisleGuard", version="1")},
            )
            if not until(1):
                return {}, []
            send(method="initialized", params={})
            send(
                method="account/rateLimits/read",
                id=2,
                params={"supportsLunaReserve": False, "excludeResetCreditDetails": True},
            )
            result = until(2)
            return result, notifications
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


def assess(limits, updates=(), confirmed=False):
    buckets = [
        limits.get("rateLimits") or {},
        *(limits.get("rateLimitsByLimitId") or {}).values(),
        *updates,
    ]
    windows, risk, exhausted = [], False, limits.get("ordinaryUsageAllowed") is False
    credits_known = False
    for b in buckets:
        credit = b.get("credits")
        if credit:
            credits_known = True
            risk |= bool(
                credit.get("hasCredits")
                or credit.get("unlimited")
                or not re.fullmatch(r"0+(\.0+)?", str(credit.get("balance") or "0"))
            )
        exhausted |= bool(b.get("rateLimitReachedType") or b.get("spendControlReached"))
        for key in ("primary", "secondary"):
            window = b.get(key)
            if window:
                exhausted |= window["usedPercent"] >= 100
                item = {k: window.get(k) for k in ("windowDurationMins", "usedPercent", "resetsAt")}
                if item not in windows:
                    windows.append(item)
    return dict(
        windows=windows,
        credits="risk" if risk else "none_reported" if credits_known else "unknown",
        status="quota_exhausted"
        if exhausted
        else "billing_blocked"
        if risk or not confirmed
        else "ready",
    )


def preflight(identity=None):
    info = dict(
        auth="unknown",
        cli=None,
        model="CLI default",
        serial=True,
        inference=False,
        budget_usd=0,
        status="environment_blocked",
        eligibility="unverified",
    )
    if os.getenv("AISLEGUARD_BUDGET_USD", "0") != "0":
        return dict(info, status="billing_blocked")
    with tempfile.TemporaryDirectory() as cwd:

        def cmd(*args):
            p = subprocess.run(
                ["codex", *args],
                cwd=cwd,
                env=clean_env(),
                timeout=10,
                check=True,
                stdout=-1,
                stderr=subprocess.STDOUT,
                text=True,
            )
            return p.stdout.strip()

        try:
            info["cli"] = re.fullmatch(r"codex-cli [\d.]+", cmd("--version"))[0]
            flags = cmd("exec", "--help")
            if cmd("login", "status") != "Logged in using ChatGPT":
                return info
            info["auth"] = "ChatGPT"
            if not all(
                k in flags
                for k in (
                    "--ephemeral",
                    "--ignore-user-config",
                    "--output-schema",
                    "--sandbox",
                    "--json",
                    "--skip-git-repo-check",
                    "--output-last-message",
                )
            ):
                return info
        except (OSError, subprocess.SubprocessError, TypeError):
            return info
        try:
            limits, notifications = rate_limits(cwd)
        except (OSError, queue.Empty, subprocess.SubprocessError):
            limits, notifications = {}, []
        info.update(
            assess(limits, notifications, os.getenv("AISLEGUARD_NO_OVERAGE_CONFIRMED") == "yes")
        )
        if identity is not None:
            active = limits.get("accountId")
            if identity and active != identity[0]:
                info["status"] = "billing_blocked"
            if not identity:
                identity.append(active)
        info["eligibility"] = "holder_confirmed" if info["status"] == "ready" else "unverified"
        info["isolation"] = "monitored development only"
        info["splits"] = ["dev"]
        info["continue"] = "make resume"
    return info


if __name__ == "__main__":
    print(json.dumps(preflight(), indent=2))
