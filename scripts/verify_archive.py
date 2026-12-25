"""No checkout, no user's Git state or dependencies in this copy."""

from pathlib import Path
import subprocess as sp, tempfile, os, json, hashlib, tarfile, signal, urllib.request

home = Path.cwd()
(home / ".cache").mkdir(exist_ok=True)
head = sp.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
env = {
    "HOME": os.environ["HOME"],
    "PATH": os.environ["PATH"],
    "LANG": "en_US.UTF-8",
    "AISLEGUARD_BUDGET_USD": "0",
}
log = []
with tempfile.TemporaryDirectory(dir=home / ".cache") as scratch:
    root = Path(scratch)
    with sp.Popen(["git", "archive", head], stdout=-1) as src:
        with tarfile.open(mode="r|", fileobj=src.stdout) as tar:
            tar.extractall(root, filter="data")
    assert not (root / ".venv").exists() and not (root / ".cache").exists()
    files = [
        "reports/replay.html",
        "reports/metrics.csv",
        "reports/effects.json",
        "reports/frontier.svg",
        "reports/recheck.svg",
        "reports/deadline.svg",
    ]

    def hashes():
        return {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in files}

    original = hashes()

    def run(*args):
        print("running", args, flush=True)
        p = sp.run(args, cwd=root, env=env, stdout=-1, stderr=sp.STDOUT, text=True, timeout=120)
        log.append(
            "$ "
            + " ".join(args)
            + "\n"
            + p.stdout.replace(str(root), "[project]").replace(str(Path.home()), "~")
        )
        if p.returncode:
            print(log[-1][-1800:])
            raise RuntimeError(args)

    run("make", "setup")
    run(".venv/bin/python", "--version")
    run("make", "gold")
    run("make", "verify")
    run("make", "bench-offline")
    run("make", "report")
    assert hashes() == original
    run("make", "replay")
    run("make", "status")
    run("make", "preview")
    with sp.Popen(
        ["make", "demo", "PORT=0"],
        cwd=root,
        env=env,
        stdout=-1,
        stderr=sp.STDOUT,
        start_new_session=True,
        text=True,
    ) as proc:
        try:
            for _ in range(20):
                line = proc.stdout.readline()
                if "http://127.0.0.1" in line:
                    break
                if proc.poll() is not None:
                    raise RuntimeError(line)
            assert line.startswith("AisleGuard http")
            url = line.split()[-1]
            assert "AisleGuard" in urllib.request.urlopen(url, timeout=3).read().decode()
            for t, a in [(9, "manual"), (10, "X")]:
                req = urllib.request.Request(
                    url + "run",
                    json.dumps(dict(scene="gold", bits="10", fee=1, deadline=t)).encode(),
                    {"Content-Type": "application/json"},
                )
                record = json.load(urllib.request.urlopen(req, timeout=3))
                assert record["trace"][0]["decision"]["target"] == a
            assert not (root / "runs/live").exists()
            log.append(
                "$ make demo PORT=0\nHTTP index OK. Gold t=10 and t=9 actions confirmed. No subscription artifacts."
            )
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGINT)
                proc.wait(timeout=5)
    assert not (root / ".cache").exists()
with open("reports/acceptance.txt", "w") as out:
    out.write(
        "Clean git archive " + head + "\nLocal CLI checks, no model provider.\n" + "\n".join(log)
    )
    out.write("\nRegenerated and matched SHA-256\n" + json.dumps(original, indent=2) + "\n")
print("Clean archive passed.", head)
