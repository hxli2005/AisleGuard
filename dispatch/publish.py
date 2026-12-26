"""Bundle audited receipts and local assets into a self-contained Chinese walkthrough."""

import base64
import csv
from pathlib import Path

from .adapter import SHA
from .bench import ROOT, atomic, dump, load
from .records import REPORT
from .study import LOCK, verify_lock


def rows(name):
    with (REPORT / f"{name}.csv").open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def timeline(log, oid):
    lines = []
    for task, order, _, _, _ in log["tasks"]:
        if order != oid:
            continue
        events = [e for e in log["events"] if e["details"].get("task_id") == task]
        accept = next((e for e in events if e["event_type"] == "TaskAssign"), None)
        finish = next((e for e in events if e["event_type"] == "TaskComplete"), None)
        lines.append(
            {
                "task": task,
                "robot": accept["details"]["robot_id"] if accept else None,
                "start": accept["timestamp"] if accept else None,
                "finish": finish["timestamp"] if finish else None,
            }
        )
    return lines


def examples(source, folder):
    for item in source["examples"]:
        for key in ("keep", "change"):
            log = load(folder / item[key]["log"])
            item[key]["timeline"] = timeline(log, item["focus"]["id"])
    return source


def legacy():
    from aisle.stories import replay_story

    cases = []
    for scene, t, label in (
        ("gold", 10, "查证时机"),
        ("route", 15, "维修封道"),
        ("change", 10, "证据失效"),
        ("late", 4, "异常上报"),
    ):
        story = replay_story(
            {
                "scene": scene,
                "deadline": t,
                "fee": 1,
                "bits": "10",
                "method": "B0",
                "event": "reserve" if scene == "change" else "",
            }
        )
        steps = []
        for r in story["trace"]:
            end = "已上报，待批准" if r["state"]["terminal"] == "escalated" else "已提交"
            steps.append((r["state"]["t"], r["decision"]["reason"] if r["decision"] else end))
        cases.append({"label": label, "title": story["config"]["title"], "steps": steps})
    return cases


def build_data():
    from .judge import LIVE, commitments, report

    primary = verify_lock()
    report(primary)
    replay = examples(load(ROOT / "replay/examples.json"), ROOT / "replay")
    if replay["method"] != primary:
        raise ValueError("wrong replay")
    models = []
    for p in commitments(primary):
        name = f"{p['seed']}-{p['group']}"
        root = LIVE / name
        modes = {m: p["policies"][m] for m in ("history", "summary")}
        for item in modes.values():
            item["calls"] = [load(root / f"call-{key}.json") for key in item["calls"]]
        models.append({"key": name, "context": p["context"], "modes": modes, "decision": p["decision"]})
    return {
        "sha": SHA,
        "legacy": legacy(),
        "freeze": load(LOCK)["digest"],
        "replay": replay,
        "summary": rows("summary"),
        "effects": rows("effects"),
        "due": rows("due-effects"),
        "pairs": rows("pairs"),
        "points": rows("points"),
        "pointSummary": rows("point-summary"),
        "models": models,
        "episodes": [r for r in rows("episodes") if r["split"] == "test"],
    }


def art_assets():
    folder = Path("app/warehouse")

    def embed(p):
        return "data:image/webp;base64," + base64.b64encode(p.read_bytes()).decode("ascii")

    return [
        {
            "image": embed(folder / f"{i}.webp"),
            "anchors": load(folder / f"{i}.json"),
            "vehicles": [embed(folder / f"robot{i}{n}.webp") for n in range(2)],
        }
        for i in range(3)
    ]


def render(data):
    template = Path("app/dispatch.html").read_text()
    icons = Path("app/warehouse/lucide.svg").read_text()
    license = Path("app/warehouse/LICENSE").read_text()
    template = template.replace(
        "<!--ICONS-->", "<!-- Lucide v1.96.0\n" + license.replace("---", "") + "-->" + icons
    )
    payload = (
        dump(dict(data, art=art_assets()))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    template = template.replace("/*STYLE*/", Path("app/dispatch.css").read_text())
    template = template.replace("/*SCRIPT*/", Path("app/dispatch.js").read_text())
    return template.replace("/*DATA*/", payload)


if __name__ == "__main__":
    atomic(REPORT / "demo.html", render(build_data()))
    print(REPORT / "demo.html")
