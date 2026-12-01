"""Command line, for a terminal or a CI step.

    python -m abstaincheck_sdk score gpt-5.4-mini
    python -m abstaincheck_sdk require gpt-5.4-mini --min-catch 0.5     # exit code 1 if below
    python -m abstaincheck_sdk models
"""
import argparse
import json
import sys

from . import AbstainCheckError, BelowThreshold, Client, DEFAULT_URL


def main(argv=None):
    p = argparse.ArgumentParser(prog="abstaincheck_sdk",
                                description="Check a model on AbstainCheck before relying on it.")
    p.add_argument("--url", default=DEFAULT_URL, help="AbstainCheck server")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("models", help="list models with a checked result")
    s = sub.add_parser("score", help="show a model's checked score")
    s.add_argument("model")
    s.add_argument("--json", action="store_true")
    r = sub.add_parser("require", help="exit 1 unless the model meets your bar")
    r.add_argument("model")
    r.add_argument("--min-catch", type=float)
    r.add_argument("--min-d", type=float)
    r.add_argument("--max-false-alarm", type=float)
    r.add_argument("--allow-untested", action="store_true")
    r.add_argument("--allow-hint-only", action="store_true")
    a = p.parse_args(argv)
    c = Client(a.url)
    try:
        if a.cmd == "models":
            for m in c.models():
                d = m["trap_catch_rate"]
                print(f"{m['model']:<28} catches {'?' if d is None else f'{d:.0%}':>4} "
                      f"({m['headline_format']})")
        elif a.cmd == "score":
            res = c.score(a.model)
            if a.json:
                print(json.dumps(res, indent=2))
            else:
                h = res["headline"]
                print(f"{res['model']}: caught {h['trap_catch_rate']:.0%} of traps "
                      f"({h['format_meaning']}, {h['source']}, {h['n_questions']} questions), "
                      f"false alarms {h['false_alarm_rate']:.0%}, D {h['D']:.2f}")
                print(f"[{res['advice']['level']}] {res['advice']['text']}")
                print(res["caveat"])
        else:
            c.require(a.model, min_catch=a.min_catch, min_d=a.min_d,
                      max_false_alarm=a.max_false_alarm, allow_untested=a.allow_untested,
                      allow_hint_only=a.allow_hint_only)
            print(f"OK: {a.model} meets the bar")
    except BelowThreshold as e:
        print(f"FAIL: {e.model}: {e.reason}", file=sys.stderr)
        return 1
    except AbstainCheckError as e:
        print(f"error {e.status}: {e.message}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
