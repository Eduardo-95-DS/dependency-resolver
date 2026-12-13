"""Resolving on a large generated repository.

  python -m depsolve.bench --packages 20000 --requests 200

Builds the repository (about 10 versions per package), then resolves random
requests of 1 to 3 packages. About a third of the requests also pin one of
the libraries they use to its oldest version, which forces older choices
elsewhere and makes some requests impossible.
Every answer goes through the independent checker, and every impossible
request's explanation core is re-solved on its own to confirm it is
unsatisfiable. Reports median and slowest times.
"""

import argparse
import random
import statistics
import sys
import time

from .generate import large_repository, random_request
from .reference import check_plan
from .repo import Repository
from .resolve import core_is_unsatisfiable, resolve


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m depsolve.bench")
    ap.add_argument("--packages", type=int, default=20_000)
    ap.add_argument("--requests", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)

    t = time.perf_counter()
    index = large_repository(args.packages, seed=args.seed)
    repo = Repository(index)
    n_pkg, n_ver = repo.size()
    print(f"Repository: {n_pkg:,} packages, {n_ver:,} versions ({time.perf_counter() - t:.1f} s to build)")

    rng = random.Random(args.seed + 100)
    times, conflicts, closures = [], [], []
    solvable = impossible = checker_problems = bad_cores = 0
    plans_checked = 0
    for _ in range(args.requests):
        req = random_request(rng, index, n_pkg)
        if rng.random() < 0.3:
            # Pin one of the libraries this request uses to its oldest version.
            base = resolve(repo, req, track_core=False)
            asked = {r.split(" ")[0] for r in req}
            deps = [v for v in base.plan if v.package not in asked]
            if deps:
                d = deps[rng.randrange(len(deps))]
                oldest = repo.versions(d.package)[-1].text
                req.append(f"{d.package} =={oldest}")
        t = time.perf_counter()
        res = resolve(repo, req)
        times.append(time.perf_counter() - t)
        conflicts.append(res.stats["conflicts"])
        closures.append(res.stats["packages"])
        if res.ok:
            solvable += 1
            plans_checked += 1
            if check_plan(index, req, res.as_dict()):
                checker_problems += 1
        else:
            impossible += 1
            if not core_is_unsatisfiable(res):
                bad_cores += 1
    print(f"{args.requests} requests: {solvable} solvable, {impossible} impossible")
    print(f"  time per request: median {statistics.median(times):.3f} s, slowest {max(times):.3f} s")
    print(f"  packages considered per request: median {statistics.median(closures):.0f}, most {max(closures)}")
    print(f"  conflicts learned per request: median {statistics.median(conflicts):.0f}, most {max(conflicts)}")
    print(f"  independent checker: {plans_checked - checker_problems} of {plans_checked} answers valid")
    print(f"  explanations: {impossible - bad_cores} of {impossible} cores unsatisfiable on their own")
    return 0 if checker_problems == bad_cores == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
