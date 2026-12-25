"""A symbolic numeric-text baseline. The only inputs are prompt and paid answers."""

from functools import lru_cache
import re


def rate(text):
    m = re.search(r"(\d+(?:\.\d+)?)(?:%| percent| (?:in|out of) (\d+))", text)
    if not m:
        raise ValueError("probability")
    return float(m[1]) / float(m[2] or 100)


def bayes(p, a, b, positive):
    if not positive:
        a, b = 1 - a, 1 - b
    q = p * a + (1 - p) * b
    return (q, p * a / q if q else p)


def parse(text):
    """Read the stated, conditionally independent checks of the binary track."""
    checks = {}
    cap = re.search(r"at most (\d+) checks", text)
    for line in text.splitlines():
        if line.startswith("Payoffs:"):
            gain, loss = map(float, re.findall(r"(\d+(?:\.\d+)?) point", line)[:2])
        if line.startswith("Base rate:"):
            p = rate(line)
        if line.startswith("(S)"):
            actions = re.search(r"\(([A-Z_]+) or ([A-Z_]+)\)", line).groups()
        elif line.startswith(("-", "(")):
            adverse, normal = line.rsplit("; otherwise", 1)
            a, b = rate(adverse.rsplit("If ", 1)[-1]), rate(normal)
            if line.startswith("-"):
                p = bayes(p, a, b, "did not find" not in line)[1]
            else:
                m = re.search(r"\(costs ([\d.]+) point", line)
                if not m and "(free)" not in line:
                    raise ValueError("price")
                checks[line[1]] = (float(m[1]) if m else 0, a, b)
    if not (1 <= len(checks) <= 12):
        raise ValueError("unsupported check count")
    return p, gain, loss, checks, int(cap[1]) if cap else len(checks), actions


def decide(text, answers, depth=6):
    return numeric_plan(parse(text), answers, depth)


def numeric_plan(parameters, answers, depth=6):
    p, gain, loss, checks, cap, actions = parameters
    checks = checks.copy()
    for key, answer in answers:
        _, a, b = checks.pop(key)
        p = bayes(p, a, b, "did not find" not in answer)[1]
    horizon = min(depth, cap - len(answers))

    @lru_cache(None)
    def visit(observations):
        belief = p
        paid = set()
        for key, positive in observations:
            _, a, b = checks[key]
            belief = bayes(belief, a, b, positive)[1]
            paid.add(key)
        score = (1 - belief) * gain - belief * loss
        best = (max(score, 0), actions[int(score < 0)])
        if len(paid) < horizon:
            for key, (cost, a, b) in checks.items():
                if key in paid:
                    continue
                q = belief * a + (1 - belief) * b
                gross = sum(
                    weight * visit(tuple(sorted(observations + ((key, positive),))))[0]
                    for weight, positive in ((q, True), (1 - q, False))
                    if weight
                )
                if gross - cost > best[0] + 1e-10:
                    best = gross - cost, key
        return best

    return visit(())[1]
