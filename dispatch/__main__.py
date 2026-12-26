"""Experiment entry points. Public benchmark is locked behind a selection receipt."""
import argparse
from .bench import BASELINES, DEV, HIGH, SCENARIOS, TEST, batch


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["dev", "freeze", "test", "report", "replay"])
    p.add_argument("--methods", nargs="+", default=BASELINES)
    p.add_argument("--scenes", nargs="+", choices=SCENARIOS, default=tuple(SCENARIOS))
    p.add_argument("--full", action="store_true")
    p.add_argument("-j", "--jobs", type=int, default=4, choices=range(1, 11))
    a = p.parse_args()
    if a.command == "dev":
        for name in a.methods:
            if name not in (*BASELINES, *HIGH):
                from .policy import METHODS
                if name not in METHODS:
                    p.error(name)
        batch("dev", a.methods, a.scenes, DEV if a.full else DEV[:2], a.jobs)
    elif a.command == "freeze":
        from .study import freeze
        freeze()
    elif a.command == "test":
        from .study import verify_lock
        batch("test", (*BASELINES, verify_lock()), tuple(SCENARIOS), TEST, a.jobs)
    elif a.command == "report":
        from .report import build
        build()
    else:
        from .replay import build
        build()


if __name__ == "__main__":
    main()
