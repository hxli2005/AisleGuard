"""Supervised serial CLI transport. Never store a raw event, stderr, or account identity."""

from contextlib import contextmanager
import json, os, queue, re, signal, subprocess, tempfile, threading, time
from pathlib import Path
from .budget import clean_env, preflight
from .domain import digest, dump
from .storage import load, atomic, now
from .tools import check_shape


class Stop(Exception):
    pass


class Temporary(Exception):
    pass


class Malformed(Exception):
    pass


def classify(message):
    text = message.lower()
    if re.search("usage.limit|quota|limit.reached|insufficient|额度", text):
        return "quota_exhausted"
    if re.search("credit|bill|payment|api.key|unauth|authentication|login|account|积分", text):
        return "billing_blocked"
    if re.search(
        "temporarily unavailable|server overloaded|temporary rate limit|connection refused", text
    ):
        return "temporary"
    return "billing_blocked" if "429" in text else "environment_blocked"


@contextmanager
def exclusive(root):
    import fcntl

    root.mkdir(parents=True, exist_ok=True)
    with (root / "serial.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("already_running")
        yield lock.fileno()


def event(raw, usage):
    try:
        row = json.loads(raw)
    except ValueError:
        raise Stop("contaminated")
    kind = row.get("type")
    if kind in ("turn.failed", "error"):
        message = dump(row)
        reason = classify(message)
        if reason == "temporary":
            m = re.search(r"retry.after\D{0,5}(\d+)", message, re.I)
            raise Temporary(int(m[1]) if m else 0)
        raise Stop(reason)
    if kind == "turn.completed":
        for k, v in (row.get("usage") or {}).items():
            if (
                k
                in (
                    "input_tokens",
                    "cached_input_tokens",
                    "output_tokens",
                    "reasoning_output_tokens",
                )
                and type(v) is int
            ):
                usage[k] = v
        return True
    if kind in ("item.started", "item.updated", "item.completed"):
        if row.get("item", {}).get("type") not in ("agent_message", "reasoning"):
            raise Stop("contaminated")
    elif kind not in ("thread.started", "turn.started"):
        raise Stop("contaminated")
    return False


def command():
    args = [
        "codex",
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--json",
        "--output-schema",
        "action.schema.json",
        "--output-last-message",
        "decision.json",
        "-c",
        'web_search="disabled"',
        "-c",
        'model_provider="openai"',
        "-c",
        'model_reasoning_effort="medium"',
    ]
    for f in (
        "shell_tool",
        "plugins",
        "hooks",
        "multi_agent",
        "apps",
        "memories",
        "in_app_browser",
    ):
        args += ["--disable", f]
    return args + ["-"]


def invoke(prompt, spec, fd, usage, timeout=120):
    with tempfile.TemporaryDirectory(prefix="ag-private-") as cwd:
        root = Path(cwd)
        atomic(root / "action.schema.json", spec)
        proc = subprocess.Popen(
            command(),
            cwd=cwd,
            env=clean_env(),
            stdin=-1,
            stdout=-1,
            stderr=-1,
            start_new_session=True,
            pass_fds=(fd,),
        )
        lines = queue.Queue()

        def pump(stream, kind):
            for line in stream:
                lines.put((kind, line))
            lines.put((kind, None))

        for name, stream in [("out", proc.stdout), ("err", proc.stderr)]:
            threading.Thread(target=pump, args=(stream, name), daemon=True).start()
        end = time.monotonic() + timeout
        done = False
        closed = 0
        failure = None
        try:
            proc.stdin.write(prompt.encode())
            proc.stdin.close()
            while closed < 2:
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise Stop("request_unknown")
                try:
                    kind, b = lines.get(timeout=remaining)
                except queue.Empty:
                    raise Stop("request_unknown")
                if b is None:
                    closed += 1
                elif kind == "out":
                    done = event(b, usage) or done
                elif classify(b.decode(errors="ignore")) in ("quota_exhausted", "billing_blocked"):
                    failure = classify(b.decode(errors="ignore"))
            proc.wait(timeout=max(0.1, end - time.monotonic()))
            if failure or proc.returncode or not done:
                raise Stop(failure or "environment_blocked")
            answer = root / "decision.json"
            if not answer.is_file() or answer.stat().st_size > 8192:
                raise Malformed()
            try:
                return json.loads(answer.read_bytes())
            except ValueError:
                raise Malformed()
        finally:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            usage["exit"] = proc.returncode
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                stream.close()


class Queue:
    def __init__(self, root=Path("runs/live"), check=None, send=invoke, sleep=time.sleep):
        self.root = root
        self.stop = root.parent / "STOP"
        self.identity = []
        self.check = check or (lambda: preflight(self.identity))
        self.send, self.sleep = send, sleep
        self.fd = None
        self.version = None
        self.isolation = None

    def halt(self, reason):
        if not self.stop.exists():
            atomic(self.stop, reason + "\n")
        raise Stop(reason)

    def gate(self, resume=False):
        if self.stop.exists() and not resume:
            raise Stop(self.stop.read_text().strip())
        previous_stop = self.stop.stat().st_mtime_ns if self.stop.exists() else None
        state = self.check()
        if state["status"] != "ready":
            self.halt(state["status"])
        version = {k: state.get(k) for k in ("cli", "model", "auth")}
        if version["auth"] != "ChatGPT" or self.version and version != self.version:
            self.halt("billing_blocked")
        self.version = version
        self.isolation = state.get("isolation")
        if resume and self.stop.exists() and self.stop.stat().st_mtime_ns == previous_stop:
            self.stop.unlink(missing_ok=True)
        if self.stop.exists():
            raise Stop(self.stop.read_text().strip())

    @contextmanager
    def session(self, resume=False):
        with exclusive(self.root) as fd:
            if (self.root / "accepted").exists():
                raise Stop("completed")
            for p in self.root.glob("call-*.json"):
                if load(p)["status"] in ("running", "request_unknown"):
                    self.halt("request_unknown")
            self.gate(resume)
            self.fd = fd
            if self.send is invoke:
                atomic(self.root / "active", str(os.getpid()))
            try:
                yield self
            finally:
                self.fd = None
                if self.send is invoke:
                    (self.root / "active").unlink(missing_ok=True)

    def ask(self, prompt, spec, meta):
        if (self.root / "accepted").exists():
            raise Stop("completed")
        if self.fd is None:
            raise Stop("no_lock")
        if len(prompt.encode()) > 48000:
            raise ValueError("input limit")
        for repair in range(2):
            text = prompt + ("\nRepair: return one valid schema object only." if repair else "")
            for retry in range(3):
                key = digest([text, spec, meta, self.version, repair, retry])
                path = self.root / ("call-" + key + ".json")
                record = load(path)
                if record and record["status"] != "cancelled_before_send":
                    if record["status"] == "done":
                        return record["answer"]
                    if record["status"] == "malformed":
                        break
                    if record["status"] == "temporary" and retry < 2:
                        continue
                    self.halt(record["status"])
                self.gate()
                usage = {}
                r = dict(
                    id=key,
                    started=now(),
                    meta=meta,
                    version=self.version,
                    input_sha=digest(text),
                    retry=retry,
                    repair=repair,
                    status="running",
                    usage=usage,
                )
                atomic(path, r)
                started = time.monotonic()
                try:
                    if self.stop.exists():
                        r["status"] = "cancelled_before_send"
                        raise Stop(self.stop.read_text().strip())
                    answer = self.send(text, spec, self.fd, usage)
                    if len(dump(answer).encode()) > 8192 or re.search(
                        r"(?i)bearer |sk-[\w-]{12,}|auth\.json|api[_ -]?key", dump(answer)
                    ):
                        raise Malformed()
                    check_shape(answer, spec)
                    r.update(answer=answer, status="done")
                except Temporary as e:
                    r["status"] = "temporary"
                    delay = max(2**retry, int(e.args[0] or 0))
                    if retry == 2 or delay > 120:
                        self.halt("temporary")
                except (Malformed, ValueError):
                    r["status"] = "malformed"
                except Stop as e:
                    if r["status"] == "running":
                        r["status"] = str(e)
                    self.halt(str(e))
                except BaseException:
                    r["status"] = "request_unknown"
                    self.halt("request_unknown")
                finally:
                    r.update(ended=now(), seconds=time.monotonic() - started)
                    atomic(path, r)
                if r["status"] == "done":
                    return answer
                if r["status"] == "malformed":
                    break
                self.sleep(delay)
        raise ValueError("invalid model output")
