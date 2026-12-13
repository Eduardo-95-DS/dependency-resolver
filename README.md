# dependency-resolver

The core of a package manager, written from scratch in Python, like the part
of pacman, apt or pip that decides what to install. Given a request ("install
app, and lib ^1.2"), it picks a version for every package needed so that
every dependency, version range and conflict is satisfied, preferring the
newest versions. When no such choice exists, it says which packages clash
and why.

Choosing versions is NP-complete, so the resolver is a SAT solver: a
hand-written CDCL solver (conflict-driven clause learning) with no SAT
library. It needs only the Python standard library.

## Quick start

```
python -m depsolve generate index.json --packages 20000        # a made-up ecosystem
python -m depsolve resolve index.json pkg12345 "pkg00042 >=1.2" --check
```

`--check` runs the independent checker on the answer; `--json` prints it as JSON.

## Repository format

```json
{"packages": {
  "libz": [
    {"version": "1.2.0", "depends": [], "conflicts": [], "files": ["lib/libz.so"]},
    {"version": "1.3.0", "depends": ["zdata ^1"], "conflicts": ["oldz <2"], "files": ["lib/libz.so"]}
  ]
}}
```

Versions are `MAJOR.MINOR.PATCH`. Ranges are comma-separated conditions that
must all hold: `*`, `>=1.2`, `>1.2`, `<=1.2`, `<1.2`, `==1.2`, `!=1.2`,
`^1.2.3` (>=1.2.3,<2.0.0; for 0.x, ^0.2.3 means >=0.2.3,<0.3.0), and
`~1.2.3` (>=1.2.3,<1.3.0). The `files` list is for the installer, which is
not written yet.

## How it works

`depsolve/resolve.py` turns a request into clauses. There is one variable
for "package p is installed" and one for "version v of p is installed". The
clauses say:
- requested packages are installed in range;
- a package is installed exactly when one of its versions is, and at most
  one version is;
- `p v depends on q R` means installing p v requires a q version in R;
- `p v conflicts with q R` forbids p v together with any q version in R.

Only packages reachable from the request get variables.

`depsolve/sat.py` is the solver: unit propagation with two watched literals,
conflict analysis to the first unique implication point, clause learning,
and non-chronological backjumping.

**Which answer is "best"** is defined exactly, so it can be checked:
- Packages are decided in a fixed order: the request first, then
  breadth-first through every version's dependencies.
- For each package, not installing it is preferred, then its newest version,
  then older ones.
- The answer is the first valid choice in that order.

In practice, requested packages get their newest possible versions, and
other packages are installed only when something needs them, with the
newest version that works.

The solver never restarts and always decides in that order with that
preference. Under those rules, the first solution CDCL finds is exactly the
first valid one in the order: a learned clause only cuts away parts of the
search that contain no solution.

**Explanations**: every learned clause remembers which input clauses it came
from. When a request is impossible, the input clauses behind the final
conflict form an unsatisfiable core, printed as sentences such as
`app 1.0 depends on lib >=2.` Example from the generated ecosystem:

```
Can't install this. Conflicting packages: pkg00045, pkg10731, pkg00087.
  You asked for pkg00045 ==0.4.6.
  You asked for pkg10731 >=2.0.4.
  pkg00087 2.6.3 depends on pkg00045 ^2.6.7.
  ...
```

The core is not minimal yet, and the sentences are a list of facts, not yet
a chain of reasons.

## Checking it

```
python -m pytest                                  # hand-made repositories, ranges, 1,500 random repositories
python -m depsolve.check --repos 10000 --seed 1   # resolver against brute force
python -m depsolve.bench --requests 200           # 20,000-package repository
```

`depsolve/reference.py` shares no code with the resolver. It re-implements
versions, ranges and the decision order, and has two parts:
- a **brute force** that tries every assignment (each package absent or one
  of its versions) in the preference order and returns the first valid one;
- an **independent checker** that confirms an answer. Requested packages are
  in range, every dependency is met, no conflict is violated, and every
  installed package is needed.

`depsolve.check` generates small repositories (3 to 7 packages, 1 to 4
versions, random ranges, conflicts and missing packages) with a random
request. When brute force finds an answer, the resolver must return exactly
the same one and the checker must accept it. When there is none, the
resolver must say so and name the packages. Its core must also be
unsatisfiable when re-solved on its own.

`depsolve.bench` builds a 20,000-package, about 190,000-version ecosystem
and resolves random requests. About a third of them also pin a library they
use to its oldest version, which forces older choices elsewhere and makes
some requests impossible. Every answer goes through the checker, and every
explanation core is re-solved.

### Current results

On a 4-core machine:

| Check | Result |
|---|---|
| 10,000 small repositories, seed 1 | 4,962 solvable, all equal to brute force and accepted by the checker; 5,038 impossible, all detected, with unsatisfiable cores naming the packages |
| 10,000 small repositories, seed 2 | 4,966 solvable and 5,034 impossible, same result |
| 200 requests on 20,000 packages and 188,227 versions | median 0.05 s, slowest 1.05 s; about 140 packages considered and 38 conflicts learned per request; 197 answers all valid; 3 impossible, all cores unsatisfiable on their own |

### Not done yet

- virtual packages (one package providing another);
- installing, removing, upgrading and rolling back packages, with a journal
  so a crash leaves the system exactly before or exactly after;
- the crash tests for that.

## Layout

```
depsolve/
  versions.py   versions and ranges
  repo.py       the repository index
  sat.py        CDCL SAT solver with cores
  resolve.py    request -> clauses -> answer or explanation
  reference.py  brute force and independent checker (no shared code)
  generate.py   small and large generated repositories
  check.py      resolver against brute force
  bench.py      large-repository benchmark
  cli.py        command line
tests/
```
