"""Generated repositories.

small_repository: 3 to 7 packages with 1 to 4 versions each, random
dependencies with random ranges, some conflicts and the occasional missing
package, plus a random request. Small enough for brute force; roughly half
of the requests can't be satisfied.

large_repository: an ecosystem with (by default) 20,000 packages and about
200,000 versions. A core of popular libraries depends on each other; other
packages depend mostly on the core and a few neighbors, with ranges such as
^1.2 or >=2,<3 that move as versions go up, and some conflicts.
"""

import random

POOL = ["0.1.0", "0.2.0", "1.0.0", "1.1.0", "1.2.0", "2.0.0", "2.1.0", "3.0.0"]
SPECS = ["*", ">={v}", "<{v}", "^{v}", "~{v}", "=={v}", ">={v},<{w}", "!={v}", "<={v}", ">{v}"]


def _spec(rng):
    s = rng.choice(SPECS)
    v, w = sorted(rng.sample(POOL, 2))
    return s.format(v=v, w=w)


def small_repository(rng):
    names = [chr(ord("a") + i) for i in range(rng.randint(3, 7))]
    packages = {}
    for name in names:
        versions = sorted(rng.sample(POOL, rng.randint(1, 4)))
        entries = []
        for v in versions:
            deps = []
            for _ in range(rng.choice([0, 0, 1, 1, 2])):
                q = rng.choice(names + ["zz"] if rng.random() < 0.05 else names)
                if q != name and q not in [d.split(" ")[0] for d in deps]:
                    deps.append(f"{q} {_spec(rng)}")
            conflicts = []
            if rng.random() < 0.15:
                q = rng.choice(names)
                if q != name:
                    conflicts.append(f"{q} {_spec(rng)}")
            entries.append({"version": v, "depends": deps, "conflicts": conflicts, "files": []})
        packages[name] = entries
    request = []
    for q in rng.sample(names, rng.randint(1, min(3, len(names)))):
        request.append(f"{q} {_spec(rng)}" if rng.random() < 0.6 else q)
    return {"packages": packages}, request


def large_repository(n_packages=20_000, mean_versions=10, core=600, seed=1):
    rng = random.Random(seed)
    names = [f"pkg{i:05d}" for i in range(n_packages)]
    packages = {}
    for i, name in enumerate(names):
        k = max(1, min(25, int(rng.expovariate(1 / mean_versions)) + 1))
        majors = rng.randint(1, 4)
        versions = []
        for _ in range(k):
            versions.append((rng.randint(0, majors), rng.randint(0, 9), rng.randint(0, 9)))
        versions = sorted(set(versions))
        # Dependencies: core packages depend on earlier core packages; the rest
        # depend mostly on the core and on a few earlier neighbors.
        if i < core:
            candidates = list(range(max(0, i - 80), i))
            n_deps = rng.choice([0, 1, 1, 2, 2, 3]) if i else 0
        else:
            candidates = list(range(0, core)) + list(range(max(core, i - 40), i))
            n_deps = rng.choice([0, 1, 2, 2, 3, 3, 4])
        dep_targets = rng.sample(candidates, min(n_deps, len(candidates))) if candidates else []
        entries = []
        for j, v in enumerate(versions):
            deps = []
            for t in dep_targets:
                if j > 0 and rng.random() < 0.1:
                    continue  # some versions drop a dependency
                tv = packages[names[t]]
                pick = tv[min(len(tv) - 1, int(len(tv) * j / max(1, len(versions))))]["version"]
                major = pick.split(".")[0]
                r = rng.random()
                if r < 0.5:
                    spec = f"^{pick}" if major != "0" else f">={pick}"
                elif r < 0.75:
                    spec = f">={pick}"
                elif r < 0.9:
                    spec = f">={major},<{int(major) + 1}"
                else:
                    spec = "*"
                deps.append(f"{names[t]} {spec}")
            conflicts = []
            if rng.random() < 0.02 and i > 0:
                t = rng.randrange(0, i)
                tv = packages[names[t]]
                conflicts.append(f"{names[t]} <{tv[len(tv) // 2]['version']}")
            files = [f"lib/{name}/{name}.py", f"share/{name}/README"]
            entries.append({"version": ".".join(map(str, v)), "depends": deps,
                            "conflicts": conflicts, "files": files})
        packages[name] = entries
    return {"packages": packages}


def random_request(rng, index, n_packages, core=600):
    """1 to 3 non-core packages, sometimes with a range."""
    names = sorted(index["packages"])
    out = []
    for _ in range(rng.randint(1, 3)):
        name = names[rng.randrange(core, n_packages)]
        if rng.random() < 0.3:
            vs = index["packages"][name]
            v = vs[rng.randrange(len(vs))]["version"]
            out.append(f"{name} >={v}")
        else:
            out.append(name)
    return out
