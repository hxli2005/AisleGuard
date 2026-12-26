"""Build a local reviewer zip with a small, explicit source allowlist and no live runner."""

import gzip
import json
import re
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/review/AisleGuard-WareMax.zip"
INCLUDE = (
    "dispatch/__init__.py",
    "dispatch/__main__.py",
    "dispatch/adapter.py",
    "dispatch/bench.py",
    "dispatch/controller.py",
    "dispatch/policy.py",
    "dispatch/records.py",
    "dispatch/study.py",
    "dispatch/report.py",
    "dispatch/replay.py",
    "dispatch/points.py",
    "dispatch/judge.py",
    "dispatch/audit.py",
    "dispatch/cohort.py",
    "dispatch/pilot.py",
    "dispatch/events/Cargo.toml",
    "dispatch/events/Cargo.lock",
    "dispatch/events/events.rs",
    "requirements-dispatch.lock",
    "scripts/dispatch_setup.sh",
    "data/dispatch/*",
    "research/dispatch/*",
    "reports/dispatch/*",
    "reports/replay.html",
    "runs/dispatch/**/*",
    "app/warehouse/LICENSE",
    "docs/dispatch/abstract.md",
    "docs/dispatch/interview.md",
    "docs/dispatch/learn.md",
    "docs/dispatch/issue-48-draft.md",
    "output/playwright/dispatch.png",
    "output/playwright/dispatch-evidence.png",
    "output/playwright/dispatch-outcome.png",
    "output/pdf/AisleGuard-one-page.pdf",
)
INTRO = """# AisleGuard / WareMax review

解压后直接打开 [离线现场](reports/dispatch/demo.html) 或 [一页图解](output/pdf/AisleGuard-one-page.pdf)。[学习路径](docs/dispatch/learn.md)只跟踪一个订单。
本地评审包专用于复核，省去了开发机缓存、旧项目服务和实时模型执行器。没有代替作者发布或授予新许可证。

[English abstract](docs/dispatch/abstract.md) · [Full-shift results](reports/dispatch/results.md) · [Raw paired data](reports/dispatch/pairs.csv) · [Model experiment](reports/dispatch/model.md) · [Freeze](research/dispatch/freeze.json)

## Verify offline

From the extracted directory, run `make dispatch-offline` with Python 3.11 or 3.12. This checks the archived hashes, rebuilds the numerical reports and validates model commitments. No account, Rust toolchain, model calls or network needed. You can also run `python3.12 review.py`.

## Re-simulate with the original engine

Use macOS or Linux with Git, curl, shasum, a C compiler, make and uv. The optional installation downloads the pinned upstream code and toolchain into a local cache. Upstream data retains the [WareMax license](data/dispatch/LICENSE).

```sh
make dispatch-install
make dispatch-dev
make dispatch-freeze
make dispatch-reproduce JOBS=5
```

The development smoke run uses seeds 2000 and 2001. The benchmark command independently runs both environments and all four methods on 1000 through 1029 in `.cache/dispatch/replica`. It compares decisions, metrics and sampling digests, excluding wall times, with the recorded experiment. Repeating the command resumes an interrupted replica without overwriting original results. `make dispatch-events` checks original actions against the unmodified native engine. `make dispatch-replay` rebuilds single-decision forks on the development trajectories. Cross-platform floating point differences should be reported, never selected away.

Evaluation code and receipts are supplied for review. No uploads, subscriptions or paid endpoints are used by this package.
"""
MAKE = """PYTHON := $(shell command -v python3.12 || command -v python3.11 || command -v python3)
JOBS ?= 4
PY = .venv-dispatch/bin/python
dispatch-offline:
	$(PYTHON) review.py
dispatch-install:
	sh scripts/dispatch_setup.sh
dispatch-dev:
	nice -n 10 $(PY) -m dispatch dev --methods auction fixed4 merge --replica -j $(JOBS)
dispatch-freeze:
	$(PYTHON) -m dispatch freeze
dispatch-reproduce:
	nice -n 10 $(PY) -m dispatch test --replica -j $(JOBS)
dispatch-events:
	$(PY) -m dispatch events
dispatch-replay:
	$(PY) -m dispatch replay -j $(JOBS)
"""
CHECK = """from pathlib import Path
from hashlib import sha256
import json
from dispatch import judge, report
from dispatch.study import verify_lock

def check_files():
    for name, expected in json.loads(Path("manifest.json").read_text()).items():
        if sha256(Path(name).read_bytes()).hexdigest() != expected:
            raise SystemExit("Changed file: "+name)

check_files()
report.build()
judge.report(verify_lock())
check_files()
print("All archived files, control tables, scores and model commitments verified.")
"""


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tracked = set(subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines())
    files = {
        "README.md": INTRO.encode(),
        "Makefile": MAKE.encode(),
        "review.py": CHECK.encode(),
        "docs/dispatch/reproduce.md": INTRO.replace("](", "](../../").encode(),
    }
    for pattern in INCLUDE:
        for p in ROOT.glob(pattern):
            name = p.relative_to(ROOT).as_posix()
            if name in tracked and p.is_file() and not p.is_symlink():
                payload = p.read_bytes()
                content = gzip.decompress(payload) if p.suffix == ".gz" else payload
                if p.suffix not in (".pdf", ".png") and re.search(
                    rb"(?i)/Users/|auth[.]json|BEGIN [A-Z ]*PRIVATE KEY|bearer [a-z0-9._-]{12,}|sk-[a-z0-9_-]{16,}",
                    content,
                ):
                    raise ValueError(f"unexpected private data in {name}")
                files[name] = payload
    files["manifest.json"] = (
        json.dumps({k: sha256(v).hexdigest() for k, v in files.items()}, sort_keys=True, indent=2) + "\n"
    ).encode()
    prefix = "AisleGuard-WareMax"
    tmp = OUT.with_suffix(".tmp")
    with ZipFile(tmp, "w") as bundle:
        for name, blob in sorted(files.items()):
            entry = ZipInfo(f"{prefix}/{name}")
            entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            bundle.writestr(entry, blob, compress_type=ZIP_DEFLATED, compresslevel=8)
    with tempfile.TemporaryDirectory() as d:
        with ZipFile(tmp) as bundle:
            bundle.extractall(d)
        subprocess.run([sys.executable, "-B", "review.py"], cwd=Path(d) / prefix, check=True)
    tmp.replace(OUT)
    digest = sha256(OUT.read_bytes()).hexdigest()
    OUT.with_suffix(".sha256").write_text(f"{digest}  {OUT.name}\n")
    print(len(files), "files", digest, OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
