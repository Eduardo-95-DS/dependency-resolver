"""Turns an install request into clauses, solves them, and explains failures.

Variables: for each package p reachable from the request, "p is installed";
for each version v of p, "p v is installed".

Clauses:
  - requested p: p is installed, with a version in the requested range;
  - p installed <-> one of its versions installed; at most one version;
  - p v depends on q R: if p v is installed, q is installed with a version in R
    (no version in R, or no package q: p v can't be installed);
  - p v conflicts with q R: p v and any q version in R can't both be installed.

Which answer is "best": packages are decided in a fixed order, the request
first and then breadth-first through every version's dependencies (newest
version first, dependencies in the order listed). For each package in that
order, not installing it is preferred, then its newest version, then older
ones. The answer is the first valid one in this order. Requested packages
are always installed, so in practice: requested packages get their newest
possible versions, and other packages are installed only when needed, with
the newest version that works.
"""

from .sat import Solver
from .versions import parse_requirement


class Result:
    def __init__(self, ok, plan=None, explanation=None, packages=None, stats=None):
        self.ok = ok
        self.plan = plan or []              # list of Version, in decision order
        self.explanation = explanation or []  # list of sentences
        self.packages = packages or []       # packages named in the explanation
        self.stats = stats or {}

    def as_dict(self):
        return {v.package: v.text for v in self.plan}


def closure_order(repo, names):
    """Request names, then breadth-first through every version's dependencies."""
    order = []
    seen = set()
    queue = []
    for n in names:
        if n not in seen:
            seen.add(n)
            queue.append(n)
    i = 0
    while i < len(queue):
        p = queue[i]
        i += 1
        order.append(p)
        for v in repo.versions(p):
            for q, _ in v.depends:
                if q not in seen:
                    seen.add(q)
                    queue.append(q)
    return order


def resolve(repo, requests, track_core=True):
    """requests: list of 'name RANGE' strings or (name, Range) pairs."""
    reqs = [parse_requirement(r) if isinstance(r, str) else r for r in requests]
    order_pkgs = closure_order(repo, [n for n, _ in reqs])
    s = Solver(track_core=track_core)
    pkg_var = {}
    ver_var = {}
    order = []
    for p in order_pkgs:
        a = s.new_var()
        pkg_var[p] = a
        order.append((a, False))
        for v in repo.versions(p):
            x = s.new_var()
            ver_var[(p, v.version)] = x
            order.append((x, True))

    def xs(name, rng):
        return [ver_var[(name, v.version)] for v in repo.versions(name) if rng.contains(v.version)]

    for name, rng in reqs:
        if not repo.versions(name):
            s.add_clause([], ("missing_request", name, str(rng)))
            continue
        s.add_clause([pkg_var[name]], ("request", name, str(rng)))
        s.add_clause(xs(name, rng), ("request", name, str(rng)))
    for p in order_pkgs:
        a = pkg_var[p]
        vs = [ver_var[(p, v.version)] for v in repo.versions(p)]
        s.add_clause([-a] + vs, None)
        for x in vs:
            s.add_clause([-x, a], None)
        for i in range(len(vs)):
            for j in range(i + 1, len(vs)):
                s.add_clause([-vs[i], -vs[j]], ("one_version", p))
        for v in repo.versions(p):
            x = ver_var[(p, v.version)]
            for q, rng in v.depends:
                desc = ("depends", p, v.text, q, str(rng))
                if not repo.versions(q):
                    s.add_clause([-x], ("missing_dep", p, v.text, q, str(rng)))
                    continue
                s.add_clause([-x] + xs(q, rng), desc)
                s.add_clause([-x, pkg_var[q]], desc)  # implied, but saves a conflict per dependency
            for q, rng in v.conflicts:
                if q not in pkg_var:
                    continue  # never installed in this request
                for y in xs(q, rng):
                    s.add_clause([-x, -y], ("conflicts", p, v.text, q, str(rng)))
    ok = s.solve(order)
    stats = {"packages": len(order_pkgs), "variables": s.nvars, "clauses": s.n_input,
             "conflicts": s.conflicts, "decisions": s.decisions}
    if ok:
        plan = []
        for p in order_pkgs:
            for v in repo.versions(p):
                if s.assign[ver_var[(p, v.version)]] == 1:
                    plan.append(v)
        return Result(True, plan=plan, stats=stats)
    core = sorted(i for i in s.core if i < s.n_input)
    descs = [s.desc[i] for i in core if s.desc[i] is not None]
    sentences, names = explain(descs)
    res = Result(False, explanation=sentences, packages=names, stats=stats)
    res.core_clauses = [list(s.clauses[i]) for i in core]
    res.nvars = s.nvars
    return res


def core_is_unsatisfiable(result):
    """Re-solve with only the clauses in the explanation's core: they alone
    must be impossible to satisfy, or the explanation is incomplete."""
    s = Solver(track_core=False)
    for _ in range(result.nvars):
        s.new_var()
    for c in result.core_clauses:
        s.add_clause(c)
    return not s.solve([(v, False) for v in range(1, result.nvars + 1)])


def explain(descs):
    """Readable sentences for the input clauses in an unsatisfiable core."""
    rank = {"missing_request": 0, "request": 1, "depends": 2, "missing_dep": 3, "conflicts": 4, "one_version": 5}
    uniq = sorted(set(descs), key=lambda d: (rank[d[0]], d[1:]))
    out = []
    names = []

    def name(n):
        if n not in names:
            names.append(n)

    for d in uniq:
        kind = d[0]
        if kind == "missing_request":
            out.append(f"You asked for {d[1]} {d[2]}, but there is no package {d[1]}.")
            name(d[1])
        elif kind == "request":
            out.append(f"You asked for {d[1]} {d[2]}.")
            name(d[1])
        elif kind == "depends":
            out.append(f"{d[1]} {d[2]} depends on {d[3]} {d[4]}.")
            name(d[1])
            name(d[3])
        elif kind == "missing_dep":
            out.append(f"{d[1]} {d[2]} depends on {d[3]} {d[4]}, which doesn't exist.")
            name(d[1])
            name(d[3])
        elif kind == "conflicts":
            out.append(f"{d[1]} {d[2]} conflicts with {d[3]} {d[4]}.")
            name(d[1])
            name(d[3])
        elif kind == "one_version":
            out.append(f"Only one version of {d[1]} can be installed.")
            name(d[1])
    return out, names


def format_plan(result):
    if result.ok:
        return "\n".join(f"  {v.package} {v.text}" for v in result.plan)
    lines = [f"Can't install this. Conflicting packages: {', '.join(result.packages)}."]
    lines += [f"  {s}" for s in result.explanation]
    return "\n".join(lines)

