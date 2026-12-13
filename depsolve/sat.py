"""A CDCL SAT solver: unit propagation with two watched literals, conflict
analysis to the first unique implication point, clause learning and
non-chronological backjumping. No SAT library.

Variables are decided in a fixed order with a fixed preferred value, and the
solver never restarts. Under those rules the first model found is the
lexicographically first one in that order: a learned clause only cuts away
parts of the search that hold no model, so no earlier model is skipped. The
resolver relies on this to define "the best answer" exactly, so it can be
checked against brute force.

Each clause remembers which input clauses it came from. When the formula is
unsatisfiable, the input clauses behind the final conflict form a core, an
unsatisfiable subset, which the resolver turns into an explanation.
"""


class Solver:
    def __init__(self, track_core=True):
        self.nvars = 0
        self.clauses = []
        self.origin = []      # per clause: frozenset of input clause ids
        self.desc = []       # per input clause: description (or None)
        self.n_input = 0
        self.watches = {}
        self.assign = [0]
        self.level = [0]
        self.reason = [-1]
        self.trail = []
        self.trail_lim = []
        self.qhead = 0
        self.units = []
        self.empty = None
        self.core = None
        self.track_core = track_core
        self.conflicts = 0
        self.decisions = 0

    # --- building -------------------------------------------------------
    def new_var(self):
        self.nvars += 1
        self.assign.append(0)
        self.level.append(0)
        self.reason.append(-1)
        return self.nvars

    def add_clause(self, lits, desc=None):
        seen = set()
        out = []
        for lit in lits:
            if -lit in seen:
                return None  # always true
            if lit not in seen:
                seen.add(lit)
                out.append(lit)
        idx = len(self.clauses)
        self.clauses.append(out)
        self.origin.append(frozenset((idx,)) if self.track_core else frozenset())
        self.desc.append(desc)
        self.n_input = len(self.clauses)
        if not out:
            if self.empty is None:
                self.empty = idx
        elif len(out) == 1:
            self.units.append(idx)
        else:
            self._watch(out[0], idx)
            self._watch(out[1], idx)
        return idx

    def _watch(self, lit, idx):
        w = self.watches.get(lit)
        if w is None:
            self.watches[lit] = [idx]
        else:
            w.append(idx)

    # --- assignment -----------------------------------------------------
    def value(self, lit):
        a = self.assign[lit if lit > 0 else -lit]
        return a if lit > 0 else -a

    def _enqueue(self, lit, reason):
        v = lit if lit > 0 else -lit
        self.assign[v] = 1 if lit > 0 else -1
        self.level[v] = len(self.trail_lim)
        self.reason[v] = reason
        self.trail.append(lit)

    def _propagate(self):
        assign = self.assign
        clauses = self.clauses
        while self.qhead < len(self.trail):
            p = self.trail[self.qhead]
            self.qhead += 1
            false_lit = -p
            ws = self.watches.get(false_lit)
            if not ws:
                continue
            keep = []
            n = len(ws)
            j = 0
            while j < n:
                ci = ws[j]
                j += 1
                c = clauses[ci]
                if c[0] == false_lit:
                    c[0], c[1] = c[1], c[0]
                first = c[0]
                fa = assign[first if first > 0 else -first]
                if (fa if first > 0 else -fa) == 1:
                    keep.append(ci)
                    continue
                moved = False
                for k in range(2, len(c)):
                    lk = c[k]
                    a = assign[lk if lk > 0 else -lk]
                    if (a if lk > 0 else -a) != -1:
                        c[1], c[k] = lk, c[1]
                        self._watch(lk, ci)
                        moved = True
                        break
                if moved:
                    continue
                keep.append(ci)
                if (fa if first > 0 else -fa) == -1:
                    keep.extend(ws[j:])
                    self.watches[false_lit] = keep
                    self.qhead = len(self.trail)
                    return ci
                self._enqueue(first, ci)
            self.watches[false_lit] = keep
        return None

    # --- conflicts ------------------------------------------------------
    def _level0_origins(self, lits):
        """Input clauses behind the level-0 values of these literals."""
        out = set()
        stack = [abs(l) for l in lits]
        done = set()
        while stack:
            v = stack.pop()
            if v in done or self.level[v] != 0:
                continue
            done.add(v)
            r = self.reason[v]
            if r < 0:
                continue
            out |= self.origin[r]
            stack.extend(abs(l) for l in self.clauses[r] if abs(l) != v)
        return out

    def _analyze(self, confl):
        cur = len(self.trail_lim)
        seen = set()
        learnt = [0]
        zero = []
        orig = set(self.origin[confl]) if self.track_core else None
        counter = 0
        p = 0
        idx = len(self.trail) - 1
        cl = confl
        while True:
            c = self.clauses[cl]
            if self.track_core and cl != confl:
                orig |= self.origin[cl]
            for q in c:
                if q == p:
                    continue
                v = q if q > 0 else -q
                if v in seen:
                    continue
                seen.add(v)
                lv = self.level[v]
                if lv == cur:
                    counter += 1
                elif lv > 0:
                    learnt.append(q)
                else:
                    zero.append(q)
            while True:
                lit = self.trail[idx]
                idx -= 1
                if abs(lit) in seen:
                    break
            p = lit
            counter -= 1
            if counter == 0:
                break
            cl = self.reason[abs(p)]
        learnt[0] = -p
        bj = 0
        if len(learnt) > 1:
            best = 1
            for i in range(2, len(learnt)):
                if self.level[abs(learnt[i])] > self.level[abs(learnt[best])]:
                    best = i
            learnt[1], learnt[best] = learnt[best], learnt[1]
            bj = self.level[abs(learnt[1])]
        if self.track_core and zero:
            orig |= self._level0_origins(zero)
        return learnt, bj, frozenset(orig) if self.track_core else frozenset()

    def _cancel_until(self, lvl, pos, start):
        if len(self.trail_lim) <= lvl:
            return start
        stop = self.trail_lim[lvl]
        for i in range(len(self.trail) - 1, stop - 1, -1):
            v = abs(self.trail[i])
            self.assign[v] = 0
            self.reason[v] = -1
            p = pos.get(v)
            if p is not None and p < start:
                start = p
        del self.trail[stop:]
        del self.trail_lim[lvl:]
        self.qhead = len(self.trail)
        return start

    # --- search ---------------------------------------------------------
    def solve(self, order):
        """order: list of (var, preferred bool). Returns True (model in
        self.assign) or False (core in self.core)."""
        if self.empty is not None:
            self.core = {self.empty}
            return False
        for ci in self.units:
            lit = self.clauses[ci][0]
            val = self.value(lit)
            if val == -1:
                self.core = set(self.origin[ci]) | self._level0_origins([lit])
                return False
            if val == 0:
                self._enqueue(lit, ci)
        pos = {v: i for i, (v, _) in enumerate(order)}
        start = 0
        while True:
            confl = self._propagate()
            if confl is not None:
                self.conflicts += 1
                if not self.trail_lim:
                    self.core = set(self.origin[confl]) | self._level0_origins(self.clauses[confl])
                    return False
                learnt, bj, orig = self._analyze(confl)
                start = self._cancel_until(bj, pos, start)
                ci = len(self.clauses)
                self.clauses.append(learnt)
                self.origin.append(orig)
                if len(learnt) == 1:
                    self._enqueue(learnt[0], ci)
                else:
                    self._watch(learnt[0], ci)
                    self._watch(learnt[1], ci)
                    self._enqueue(learnt[0], ci)
                continue
            while start < len(order) and self.assign[order[start][0]] != 0:
                start += 1
            if start == len(order):
                # Variables outside the order: give them their false value.
                for v in range(1, self.nvars + 1):
                    if self.assign[v] == 0:
                        self.trail_lim.append(len(self.trail))
                        self._enqueue(-v, -1)
                        if self._propagate() is not None:
                            raise RuntimeError("every variable that matters must be in the order")
                return True
            v, pref = order[start]
            self.decisions += 1
            self.trail_lim.append(len(self.trail))
            self._enqueue(v if pref else -v, -1)
