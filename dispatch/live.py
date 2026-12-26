"""Opt-in experimental subject. No paid API, no purchases, no changes to AG-1."""

import argparse
import json
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from aisle.budget import clean_env, rate_limits
from aisle.runner import Stop, Temporary, classify, command, event, exclusive

from .adapter import Trial
from .bench import ROOT, SCRATCH, atomic, dump, load, sha
from .points import (
    GROUPS,
    LIMIT,
    MODEL,
    MODES,
    PROMPT,
    SEEDS,
    execute,
    point,
    request,
    schema,
)

LIVE = ROOT / "model"
PRIVATE = SCRATCH / "subject"
STOP = PRIVATE / "STOP"


def gate(confirmed):
    """The explicit switch attests to a checked account setting, never inferred from balance."""
    if not confirmed or STOP.exists():
        raise Stop("missing_confirmation_or_stopped")
    with tempfile.TemporaryDirectory() as tmp:

        def cli(*args):
            return subprocess.check_output(
                ["codex", *args],
                cwd=tmp,
                env=clean_env(),
                timeout=10,
                stderr=subprocess.STDOUT,
                text=True,
            ).strip()

        if cli("login", "status") != "Logged in using ChatGPT":
            raise Stop("chatgpt_login_required")
        version = cli("--version")
        result, notices = rate_limits(tmp)
    identity = result.get("accountId")
    if not identity or result.get("ordinaryUsageAllowed") is not True:
        raise Stop("no_verified_allowance")
    buckets = [
        result.get("rateLimits") or {},
        *(result.get("rateLimitsByLimitId") or {}).values(),
        *notices,
    ]
    for b in buckets:
        if (
            b.get("planType") not in ("pro", "plus", "promax", "prolite")
            or b.get("spendControlReached") is not False
            or b.get("rateLimitReachedType")
            or not b.get("primary")
            or (b.get("credits") or {}).get("unlimited")
        ):
            raise Stop("unverified_account_or_limit")
        for window in (b.get("primary"), b.get("secondary")):
            if window and not 0 <= window.get("usedPercent", 100) < 95:
                raise Stop("quota_guard")
    # Local continuity only. Never ship identity, credit amount or credential data.
    fingerprint = sha(dump([identity, version, MODEL]).encode())
    lock = PRIVATE / "identity"
    if lock.exists() and lock.read_text() != fingerprint:
        raise Stop("account_or_cli_changed")
    if not lock.exists():
        if any(LIVE.glob("*/call-*.json")):
            raise Stop("session_identity_missing")
        atomic(lock, fingerprint)
    return version


def invoke(prompt, spec):
    """Single isolated JSON action. Log redacted usage and the submitted answer only."""
    cmd = command()[:-1] + ["--model", MODEL, "--disable", "browser_use", "-"]
    with tempfile.TemporaryDirectory(prefix="dispatch-") as d:
        atomic(Path(d) / "action.schema.json", dump(spec))
        proc = subprocess.run(
            cmd,
            cwd=d,
            env=clean_env(),
            input=prompt.encode(),
            stdout=-1,
            stderr=-1,
            timeout=120,
            start_new_session=True,
            check=False,
        )
        usage = {}
        done = False
        for line in proc.stdout.splitlines():
            done = event(line, usage) or done
        if proc.returncode or not done:
            raise Stop(classify(proc.stderr.decode(errors="replace")))
        p = Path(d) / "decision.json"
        if not p.is_file() or p.stat().st_size > 8192:
            return None, usage
        try:
            return json.loads(p.read_bytes()), usage
        except ValueError:
            return None, usage


def ask(root, prompt, spec, confirmed):
    key = sha(dump([MODEL, "medium", prompt, spec]).encode())
    rec = root / f"call-{key}.json"
    if rec.exists():
        r = load(rec)
        if r["status"] != "done":
            raise Stop(r["status"])
        return r
    version = gate(confirmed)
    r = {
        "model": MODEL,
        "effort": "medium",
        "cli": version,
        "auth": "ChatGPT",
        "input_sha": key,
        "started": datetime.now(UTC).isoformat(),
        "status": "started",
    }
    if STOP.exists():
        raise Stop("stopped")
    atomic(rec, dump(r))
    t = perf_counter()
    try:
        answer, usage = invoke(prompt, spec)
        r.update(status="done", answer=answer, usage=usage)
    except subprocess.TimeoutExpired:
        r.update(status="timeout")
    except Temporary:
        r.update(status="temporary")
    except Stop as exc:
        r.update(status=str(exc))
    finally:
        r["seconds"] = perf_counter() - t
        atomic(rec, dump(r))
    if r["status"] != "done":
        atomic(STOP, r["status"])
        raise Stop(r["status"])
    return r


def session(env, ctx, seed, k, mode, root, confirmed):
    path = root / f"{mode}.json"
    if path.exists():
        return load(path)
    trial, history, refs = Trial(env, seed, k), [], []
    status, slot = "unresolved", None
    for i in range(LIMIT):
        view = request(ctx, history, trial.limit - trial.spent, mode)
        prompt = PROMPT + "\n" + dump(view)
        spec = schema(len(ctx["candidates"]), history)
        if len(prompt.encode()) > 48000:
            status = "input_limit"
            break
        r = ask(root, prompt, spec, confirmed)
        action = r["answer"]
        refs.append(r["input_sha"])
        try:
            final, value = execute(action, ctx, history, trial)
        except ValueError as exc:
            status = "invalid"
            history.append({"action": action, "error": str(exc)})
            break
        if final:
            status, slot = "submitted", value
            history.append({"action": action})
            break
        history.append({"id": f"E{i + 1}", "action": action, "result": value})
    result = {
        "mode": mode,
        "status": status,
        "slot": slot,
        "calls": refs,
        "history": history,
        "branches": trial.spent,
        "batches": trial.calls,
    }
    atomic(path, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


def run(confirmed, single=False):
    if not confirmed:
        raise Stop("existing allowance only: verify automatic reload is off before opt-in")
    with exclusive(PRIVATE):
        # Do not retry calls whose execution or charge status is uncertain.
        for p in LIVE.glob("*/call-*.json"):
            if load(p)["status"] != "done":
                raise Stop("review unfinished call " + str(p))
        gate(confirmed)
        for seed in SEEDS:
            for group in GROUPS:
                root = LIVE / f"{seed}-{group}"
                if all((root / f"{m}.json").exists() for m in MODES):
                    continue
                target = point(seed, group)
                if not target:
                    atomic(root / "missing.json", dump({"seed": seed, "group": group}))
                    continue
                env, _obs, k, ctx = target
                state = {"seed": seed, "group": group, "decision": k, "context": ctx}
                path = root / "point.json"
                if path.exists() and load(path) != state:
                    raise Stop("snapshot mismatch")
                atomic(path, dump(state))
                for mode in MODES if seed % 2 == 0 else MODES[::-1]:
                    r = session(env, ctx, seed, k, mode, root, confirmed)
                    print(seed, group, mode, r["status"], len(r["calls"]), "calls", flush=True)
                    if single:
                        return


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--existing-only",
        action="store_true",
        help="I verified the CLI billing account cannot auto-reload or incur a new charge.",
    )
    p.add_argument(
        "--pilot", action="store_true", help="First real experimental case, reused in the study"
    )
    p.add_argument(
        "--replica", action="store_true", help="Fresh opt-in queue, separate from published subjects"
    )
    args = p.parse_args()
    if args.replica:
        LIVE = SCRATCH / "replica-subjects/model"
        PRIVATE = SCRATCH / "replica-subjects/private"
        STOP = PRIVATE / "STOP"
    try:
        run(args.existing_only, args.pilot)
    except Stop as exc:
        p.exit(2, f"No further request: {exc}\n")
    if args.replica and not args.pilot:
        from . import judge
        from .study import verify_lock

        judge.LIVE = LIVE
        judge.POINTS = LIVE.parent / "points"
        judge.REPORT = LIVE.parent / "report"
        judge.evaluate(verify_lock(), jobs=1)
