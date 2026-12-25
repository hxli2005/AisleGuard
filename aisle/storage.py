"""Atomic, local-only experiment snapshots."""

import gzip
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from .domain import dump, digest


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(content, bytes):
        content = content if isinstance(content, str) else dump(content) + "\n"
        content = content.encode()
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def load(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes())


def packed(path, rows):
    atomic(path, gzip.compress(dump(rows).encode(), mtime=0))


def append(path, row):
    p = Path(path)
    atomic(p, (p.read_text() if p.exists() else "") + dump(row) + "\n")


def checkpoint(phase, note, following, **extra):
    path = "runs/manifest.json"
    info = load(path, {})
    info.update(phase=phase, note=note, next=following, updated=now(), **extra)
    atomic(path, info)
    append("research/decisions.jsonl", info)
    status = f"""# AisleGuard · {phase}

{note}

后续工作为{following}

- 最近更新 {info["updated"]}
- 运行状态 {info.get("status", "offline")}，项目模型请求 {info.get("calls", 0)}，额外支出预算 0 USD
- 演示 `make demo`，检查 `make verify`，报告 `make report`
- 仅在账户持有人核实无任何额外抵扣渠道后主动执行 `AISLEGUARD_NO_OVERAGE_CONFIRMED=yes make resume`
- [实验报告](reports/latest.md) · [版本记录](research/decisions.jsonl) · [账本](runs/manifest.json)
"""
    atomic("STATUS.md", status)
    report = Path("reports/latest.md")
    if report.exists() and report.read_text().startswith("# Knowing"):
        atomic(
            report,
            report.read_text().split("<!-- progress -->")[0].rstrip()
            + "\n\n<!-- progress -->\n"
            + note
            + "\n",
        )
    else:
        atomic(report, status)


def fingerprint(files):
    return digest({name: Path(name).read_text() for name in files})
