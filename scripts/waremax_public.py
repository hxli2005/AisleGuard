"""Read-only records of what was publicly visible when the comparison was chosen."""

import argparse
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

BASE = "https://api.github.com/repos/darg-labs/waremax/"
CACHE = Path(".cache/dispatch")
OUT = Path("research/dispatch")


def capture(tag):
    def fetch(item):
        name = f"{tag}-" + item.split("?")[0].replace("/", "-") + ".json"
        path = CACHE / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["curl", "--retry", "2", "-fsSL", BASE + item, "-o", str(path)], check=True)
        return json.loads(path.read_bytes())

    issues = fetch("issues?state=all&per_page=100")
    pulls = fetch("pulls?state=all&per_page=100")
    comments = fetch("issues/48/comments")
    release = fetch("releases/latest")
    stamp = (CACHE / (tag + "-issues.json")).stat().st_mtime
    sha = subprocess.check_output(
        ["git", "ls-remote", "https://github.com/darg-labs/waremax.git", "HEAD"], text=True
    ).split()[0]
    return {
        "utc": datetime.fromtimestamp(stamp, UTC).isoformat(),
        "head": sha,
        "release": release["tag_name"],
        "issue_count_including_pr": len(issues),
        "pull_count": len(pulls),
        "comments_48": len(comments),
        "issues": [
            {
                "id": i["number"],
                "title": i["title"],
                "state": i["state"],
                "url": i["html_url"],
                "updated": i["updated_at"],
            }
            for i in issues
            if "pull_request" not in i
            and (i["number"] in (43, 47, 48, 64, 72, 73, 74) or i["number"] > 80)
        ],
        "pulls": [{"id": i["number"], "title": i["title"], "url": i["html_url"]} for i in pulls],
        "forks": [i["html_url"] for i in fetch("forks?per_page=100")],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("tag", choices=("start", "finish"))
    tag = p.parse_args().tag
    output = OUT / f"upstream-{tag}.json"
    if output.exists():
        raise SystemExit("already recorded")
    sample = capture(tag)
    output.write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n")
    print(sample["utc"], sample["head"], sample["issue_count_including_pr"], sample["pull_count"])
