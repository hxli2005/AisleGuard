"""Experiment entry points. Public benchmark is locked behind a selection receipt."""

import argparse

from .bench import BASELINES, DEV, HIGH, SCENARIOS, TEST, batch


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "command", choices=["dev", "freeze", "test", "report", "replay", "grid", "points", "events"]
    )
    p.add_argument("--methods", nargs="+", default=BASELINES)
    p.add_argument("--scenes", nargs="+", choices=SCENARIOS, default=tuple(SCENARIOS))
    p.add_argument("--full", action="store_true")
    p.add_argument("-j", "--jobs", type=int, default=4, choices=range(1, 11))
    p.add_argument(
        "--replica",
        action="store_true",
        help="Separate simulation receipts under .cache, compare to the archive",
    )
    a = p.parse_args()
    if a.command == "dev":
        for name in a.methods:
            if name not in (*BASELINES, *HIGH):
                from .policy import METHODS

                if name not in METHODS:
                    p.error(name)
        batch("dev", a.methods, a.scenes, DEV if a.full else DEV[:2], a.jobs, a.replica)
    elif a.command == "grid":
        from .study import FULL, SCREEN

        batch("dev", (*FULL, *SCREEN), tuple(SCENARIOS), DEV[:2], a.jobs, a.replica)
        batch("dev", FULL, tuple(SCENARIOS), DEV[2:], a.jobs, a.replica)
    elif a.command == "freeze":
        from .study import freeze

        freeze()
    elif a.command == "test":
        from .study import verify_lock

        batch("test", (*BASELINES, verify_lock()), tuple(SCENARIOS), TEST, a.jobs, a.replica)
    elif a.command == "points":
        from .judge import evaluate
        from .study import verify_lock

        evaluate(verify_lock(), a.jobs)
    elif a.command == "events":
        from .audit import inspect_all

        inspect_all()
    elif a.command == "report":
        from .report import build

        build()
    else:
        from .replay import build

        build(a.jobs)


if __name__ == "__main__":
    main()
