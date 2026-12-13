"""The resolver against brute force on small generated repositories.

  python -m depsolve.check --repos 10000 --seed 1

For each repository and request: when brute force finds an answer, the
resolver must return exactly the same one (the first valid answer in the
preference order) and the independent checker must accept it; when brute
force finds none, the resolver must say so, name the conflicting packages,
and its core of clauses must be unsatisfiable on its own.
"""

import argparse
import random
import sys
import time

from .generate import small_repository
from .reference import brute_resolve, check_plan
from .repo import Repository
from .resolve import core_is_unsatisfiable, resolve


def run(repos, seed, show=5, out=sys.stdout):
    rng = random.Random(seed)
    counts = {"solvable": 0, "impossible": 0, "mismatch": 0, "checker": 0, "bad_core": 0, "unnamed": 0}
    examples = []
    start = time.perf_counter()
    for i in range(repos):
        index, req = small_repository(rng)
        res = resolve(Repository(index), req)
        truth = brute_resolve(index, req)
        if truth is None:
            counts["impossible"] += 1
            if res.ok:
                counts["mismatch"] += 1
                examples.append((i, req, "resolver found an answer, brute force found none"))
            else:
                if not core_is_unsatisfiable(res):
                    counts["bad_core"] += 1
                    examples.append((i, req, "explanation core is satisfiable"))
                if not res.packages:
                    counts["unnamed"] += 1
        else:
            counts["solvable"] += 1
            if not res.ok or res.as_dict() != truth:
                counts["mismatch"] += 1
                examples.append((i, req, f"resolver {res.as_dict() if res.ok else 'none'} vs brute force {truth}"))
            elif check_plan(index, req, res.as_dict()):
                counts["checker"] += 1
                examples.append((i, req, "checker rejected the answer"))
    elapsed = time.perf_counter() - start
    good = counts["mismatch"] == counts["checker"] == counts["bad_core"] == counts["unnamed"] == 0
    print(f"{repos} repositories (seed {seed}) in {elapsed:.0f} s: {counts['solvable']} solvable, "
          f"{counts['impossible']} impossible; {'all match brute force' if good else 'PROBLEMS'}", file=out)
    print("  " + ", ".join(f"{k} {v}" for k, v in counts.items()), file=out)
    for ex in examples[:show]:
        print(f"  repository {ex[0]}, request {ex[1]}: {ex[2]}", file=out)
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m depsolve.check")
    ap.add_argument("--repos", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)
    c = run(args.repos, args.seed)
    return 0 if c["mismatch"] == c["checker"] == c["bad_core"] == c["unnamed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
