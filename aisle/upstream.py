"""Download pinned public files only to an ignored project cache. Verify before import."""

import argparse, base64, hashlib, json, subprocess, tarfile
from pathlib import Path
from .storage import load, atomic

SOURCES = load("research/upstream.json")
FAR = "faraday-industrial-benchmark"


def verify(name, root=None):
    root = Path(root or Path(".cache", name))
    for file, m in SOURCES[name]["files"].items():
        if hashlib.sha256((root / file).read_bytes()).hexdigest() != m["sha256"]:
            raise ValueError("upstream drift: " + file)
    return root


def fetch(name):
    info = SOURCES[name]
    root = Path(".cache", name)
    root.mkdir(parents=True, exist_ok=True)

    def save(file, data):
        if hashlib.sha256(data).hexdigest() != info["files"][file]["sha256"]:
            raise ValueError("download mismatch: " + file)
        atomic(root / file, data)

    needed = {f for f in info["files"] if not (root / f).exists()}
    opts = ["curl", "-q", "-fsSL", "--proto", "=https", "--retry", "2", "--max-time", "300"]
    if name == FAR and needed:
        tar = root / "upstream.tar.gz"
        subprocess.run(
            opts
            + [
                f"https://codeload.github.com/{info['repo']}/tar.gz/{info['commit']}",
                "-o",
                str(tar),
            ],
            check=True,
        )
        with tarfile.open(tar) as arc:
            for m in arc:
                key = m.name.partition("/")[2]
                if key in needed and m.isfile():
                    save(key, arc.extractfile(m).read())
                    needed.remove(key)
                if not needed:
                    break
        tar.unlink()
    for file in sorted(needed):
        sha = info["files"][file]["blob"]
        response = json.loads(
            subprocess.check_output(
                opts + [f"https://api.github.com/repos/{info['repo']}/git/blobs/{sha}"]
            )
        )
        save(file, base64.b64decode(response["content"]))
    verify(name)
    print(name, info["commit"], "verified")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="+", choices=SOURCES)
    for name in p.parse_args().names:
        fetch(name)
