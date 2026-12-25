"""Typed public tool interface. This module has no access to the simulator."""

from .domain import adjustment, fits, latest, queries, references

TOOLS = ("inspect", "simulate", "verify", "ask", "commit", "escalate", "wait")
TEXT = {"type": "string"}
LIST = {"type": "array", "items": TEXT}


def schema(props):
    return dict(type="object", properties=props, required=list(props), additionalProperties=False)


ACTION = schema(
    dict(
        tool=dict(type="string", enum=list(TOOLS)),
        target=TEXT,
        source=TEXT,
        evidence_ids=LIST,
        premises=LIST,
        unknowns=LIST,
        assumptions=LIST,
        constraints=LIST,
        change=dict(type="integer", enum=[-1, 0, 1, 3, 5]),
        reason=TEXT,
    )
)


def check_shape(data, spec=ACTION):
    if spec["type"] == "object":
        if not isinstance(data, dict) or set(data) != set(spec["properties"]):
            raise ValueError("fields")
        for k, v in data.items():
            check_shape(v, spec["properties"][k])
    elif spec["type"] == "array":
        if not isinstance(data, list) or len(data) > 32:
            raise ValueError("array")
        for item in data:
            check_shape(item, spec["items"])
    elif (
        type(data)
        is not {"integer": int, "number": float, "string": str, "boolean": bool}[spec["type"]]
    ):
        raise ValueError("type")
    elif isinstance(data, str) and len(data) > 320:
        raise ValueError("oversize")
    if "enum" in spec and data not in spec["enum"]:
        raise ValueError("enum")


def verb(c, a):
    if a in c["fields"]:
        return "ask" if c["fields"][a].get("approval") else "inspect"
    if a in c["plans"]:
        return "commit"
    return "escalate" if a == "escalate" else "wait"


def request(c, s, a, reason):
    needs = c["plans"].get(a, {}).get("needs", {})
    facts = latest(s)
    return dict(
        tool=verb(c, a),
        target=a,
        source=c["fields"].get(a, {}).get("source", ""),
        evidence_ids=references(s, needs if needs else facts),
        premises=[k for k in needs if k in facts],
        unknowns=[k for k in c["fields"] if k not in facts],
        assumptions=[],
        constraints=[],
        change=(adjustment(c, s) or -1) if a == "escalate" else -1,
        reason=reason,
    )


def validate(c, s, d):
    check_shape(d)
    a, tool = d["target"], d["tool"]
    if not d["reason"].strip() or s["terminal"] or s["steps"] < 1:
        raise ValueError("invalid state or reason")
    if not set(d["evidence_ids"]) <= {e["id"] for e in s["evidence"]}:
        raise ValueError("unknown citation")
    if d["change"] != -1 and tool != "escalate":
        raise ValueError("unexpected adjustment")
    if d["source"] != c["fields"].get(a, {}).get("source", ""):
        raise ValueError("scope")
    if tool in ("simulate", "verify"):
        if (
            a not in c["plans"]
            or s["steps"] <= 1
            or s.get("local", 0) >= 2
            or c["escalation"] is None
        ):
            raise ValueError("local calculation unavailable")
        needs = c["plans"][a]["needs"]
        if not set(d["constraints"]) <= set(needs) | {"deadline"}:
            raise ValueError("unknown constraint")
        if tool == "verify" and d["assumptions"]:
            raise ValueError("no assumptions in verification")
        if not set(d["assumptions"]) <= {k + "=" + v for k in needs for v in ("true", "false")}:
            raise ValueError("invalid hypothesis")
        if len(set(x.split("=")[0] for x in d["assumptions"])) != len(d["assumptions"]):
            raise ValueError("conflicting hypothesis")
        return
    if (
        d["constraints"]
        or d["assumptions"]
        or tool != verb(c, a)
        or not (
            a in c["plans"] or a in queries(c, s) or a == "escalate" and c["escalation"] is not None
        )
    ):
        raise ValueError("tool or budget")


def compute(c, s, d):
    """Verify only cited facts. Explicit assumptions are kept separate from proof."""
    validate(c, s, d)
    p = c["plans"][d["target"]]
    facts = {e["key"]: e for e in s["evidence"] if e["valid"] and e["id"] in d["evidence_ids"]}
    assumed = {v.split("=")[0]: v.endswith("=true") for v in d["assumptions"]}
    checks = {
        k: dict(
            status="unknown" if k not in facts else "met" if facts[k]["value"] == b else "failed",
            citation=facts[k]["id"] if k in facts else None,
        )
        for k, b in p["needs"].items()
    }
    checks["deadline"] = dict(status="met" if s["t"] + p["duration"] <= c["deadline"] else "failed")
    return dict(
        checks={k: checks[k] for k in d["constraints"] or checks},
        finish=s["t"] + p["duration"],
        cost=p["cost"],
        assumptions=assumed,
        distance=p.get("distance"),
        conditional=fits(
            p, s["t"], c["deadline"], {k: e["value"] for k, e in facts.items()} | assumed
        ),
    )
