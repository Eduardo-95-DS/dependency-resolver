"""Command-line interface.

  python -m depsolve generate INDEX.json [--packages 20000] [--seed 1]
  python -m depsolve resolve INDEX.json "pkg01234" "pkg00010 >=1.2" [--check]
  python -m depsolve.check --repos 10000
  python -m depsolve.bench --requests 200
"""

import argparse
import json
import sys
import time

from .generate import large_repository
from .reference import check_plan
from .repo import Repository
from .resolve import format_plan, resolve
from .versions import SpecError


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m depsolve", description="Package dependency resolver")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("generate", help="write a generated repository index")
    p.add_argument("index")
    p.add_argument("--packages", type=int, default=20_000)
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("resolve", help="pick versions for a request")
    p.add_argument("index")
    p.add_argument("request", nargs="+", help='requirements like "libz" or "libz ^1.2"')
    p.add_argument("--check", action="store_true", help="run the independent checker on the answer")
    p.add_argument("--json", action="store_true", help="print the answer as JSON")
    args = ap.parse_args(argv)

    if args.cmd == "generate":
        index = large_repository(args.packages, seed=args.seed)
        with open(args.index, "w") as f:
            json.dump(index, f)
        n_ver = sum(len(v) for v in index["packages"].values())
        print(f"Wrote {len(index['packages']):,} packages and {n_ver:,} versions to {args.index}")
        return 0

    t = time.perf_counter()
    try:
        repo = Repository.load(args.index)
        loaded = time.perf_counter() - t
        t = time.perf_counter()
        res = resolve(repo, args.request)
    except SpecError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    elapsed = time.perf_counter() - t
    if args.json:
        print(json.dumps({"ok": res.ok, "plan": res.as_dict(), "explanation": res.explanation}, indent=1))
    else:
        print(f"{'Install' if res.ok else 'Impossible'} ({len(res.plan)} packages, resolved in {elapsed:.3f} s, "
              f"index loaded in {loaded:.1f} s):")
        print(format_plan(res))
    if args.check and res.ok:
        problems = check_plan(repo.raw, args.request, res.as_dict())
        print("Checker: answer is valid" if not problems else "Checker found problems:\n  " + "\n  ".join(problems))
        return 1 if problems else 0
    return 0 if res.ok else 1
