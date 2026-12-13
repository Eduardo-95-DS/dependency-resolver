"""Reference code the resolver is checked against. It shares no code with it:
versions, ranges and the decision order are implemented again here, plainly.

brute_resolve: tries every assignment (each package absent or one of its
versions) in the resolver's preference order and returns the first valid
one, or None when there is none. Only for small repositories.

check_plan: an independent checker for any answer. It confirms the requested
packages are installed in range, every dependency is met, no conflict is
violated, there is one version per package, and every installed package is
needed (reachable from the request through installed dependencies).
"""

from itertools import product


def _ver(text):
    parts = [int(x) for x in text.strip().split(".")]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def _ok(version, spec):
    """Does a version tuple satisfy a range text? Written independently."""
    spec = spec.strip()
    if spec in ("", "*"):
        return True
    for cond in spec.split(","):
        cond = cond.strip()
        for op in (">=", "<=", "==", "!=", ">", "<", "^", "~"):
            if cond.startswith(op):
                rest = cond[len(op):].strip()
                break
        else:
            op, rest = "==", cond
        w = _ver(rest)
        n = len(rest.split("."))
        if op == "^":
            if w[0] > 0:
                hi = (w[0] + 1, 0, 0)
            elif w[1] > 0:
                hi = (0, w[1] + 1, 0)
            else:
                hi = (0, 0, w[2] + 1)
            good = w <= version < hi
        elif op == "~":
            hi = (w[0] + 1, 0, 0) if n == 1 else (w[0], w[1] + 1, 0)
            good = w <= version < hi
        else:
            good = {">=": version >= w, "<=": version <= w, ">": version > w,
                    "<": version < w, "==": version == w, "!=": version != w}[op]
        if not good:
            return False
    return True


def _req(text):
    text = text.strip()
    if " " in text:
        name, spec = text.split(" ", 1)
        return name, spec.strip()
    for i, ch in enumerate(text):
        if ch in "<>=!^~":
            return text[:i], text[i:]
    return text, "*"


def _versions(index, name):
    vs = index["packages"].get(name, [])
    return sorted(vs, key=lambda v: _ver(v["version"]), reverse=True)


def _order(index, names):
    order, seen = [], set()
    for n in names:
        if n not in seen:
            seen.add(n)
            order.append(n)
    i = 0
    while i < len(order):
        for v in _versions(index, order[i]):
            for d in v.get("depends", []):
                q = _req(d)[0]
                if q not in seen:
                    seen.add(q)
                    order.append(q)
        i += 1
    return order


def _valid(index, requests, chosen):
    """chosen: {name: version dict or None}."""
    for name, spec in requests:
        v = chosen.get(name)
        if v is None or not _ok(_ver(v["version"]), spec):
            return False
    for name, v in chosen.items():
        if v is None:
            continue
        for d in v.get("depends", []):
            q, spec = _req(d)
            w = chosen.get(q)
            if w is None or not _ok(_ver(w["version"]), spec):
                return False
        for c in v.get("conflicts", []):
            q, spec = _req(c)
            w = chosen.get(q)
            if w is not None and _ok(_ver(w["version"]), spec):
                return False
    return True


def brute_resolve(index, request_texts, limit=2_000_000):
    """{name: version text} for the first valid assignment, or None."""
    requests = [_req(r) for r in request_texts]
    order = _order(index, [n for n, _ in requests])
    choices = [[None] + _versions(index, p) for p in order]
    count = 0
    for combo in product(*choices):
        count += 1
        if count > limit:
            raise RuntimeError("repository too large for brute force")
        chosen = dict(zip(order, combo))
        if _valid(index, requests, chosen):
            return {p: v["version"] for p, v in chosen.items() if v is not None}
    return None


def check_plan(index, request_texts, plan):
    """Problems with an answer {name: version text}; empty when it is valid."""
    problems = []
    requests = [_req(r) for r in request_texts]
    chosen = {}
    for name, vt in plan.items():
        match = [v for v in index["packages"].get(name, []) if _ver(v["version"]) == _ver(vt)]
        if not match:
            problems.append(f"{name} {vt} is not in the index")
        else:
            chosen[name] = match[0]
    for name, spec in requests:
        v = chosen.get(name)
        if v is None:
            problems.append(f"requested {name} is not installed")
        elif not _ok(_ver(v["version"]), spec):
            problems.append(f"requested {name} {spec} but {v['version']} is installed")
    for name, v in chosen.items():
        for d in v.get("depends", []):
            q, spec = _req(d)
            w = chosen.get(q)
            if w is None or not _ok(_ver(w["version"]), spec):
                problems.append(f"{name} {v['version']} needs {q} {spec}")
        for c in v.get("conflicts", []):
            q, spec = _req(c)
            w = chosen.get(q)
            if w is not None and _ok(_ver(w["version"]), spec):
                problems.append(f"{name} {v['version']} conflicts with installed {q} {w['version']}")
    # Every installed package must be needed.
    reach = set()
    stack = [n for n, _ in requests if n in chosen]
    while stack:
        p = stack.pop()
        if p in reach:
            continue
        reach.add(p)
        for d in chosen[p].get("depends", []):
            q = _req(d)[0]
            if q in chosen and q not in reach:
                stack.append(q)
    for name in chosen:
        if name not in reach:
            problems.append(f"{name} is installed but nothing needs it")
    return problems
