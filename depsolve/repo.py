"""The package repository: a JSON index of packages and their versions.

  {"packages": {
     "libz": [
       {"version": "1.2.0", "depends": [], "conflicts": [], "files": ["lib/libz.so"]},
       {"version": "1.3.0", "depends": ["zlib-data ^1"], "conflicts": ["oldz <2"], "files": [...]}
     ], ...}}

Each version lists the packages it needs ("depends"), the versions it can't
be installed with ("conflicts"), and the files it installs ("files"; used by
the installer, which is not written yet).
"""

import json

from .versions import format_version, parse_requirement, parse_version


class Version:
    __slots__ = ("package", "version", "text", "depends", "conflicts", "files")

    def __init__(self, package, text, depends, conflicts, files):
        self.package = package
        self.text = text
        self.version = parse_version(text)
        self.depends = [parse_requirement(d) for d in depends]
        self.conflicts = [parse_requirement(c) for c in conflicts]
        self.files = list(files)

    def __repr__(self):
        return f"{self.package} {self.text}"


class Repository:
    def __init__(self, data):
        self.raw = data
        self.packages = {}
        for name, versions in data.get("packages", {}).items():
            vs = [Version(name, v["version"], v.get("depends", []), v.get("conflicts", []), v.get("files", []))
                  for v in versions]
            vs.sort(key=lambda v: v.version, reverse=True)  # newest first
            seen = set()
            for v in vs:
                if v.version in seen:
                    raise ValueError(f"{name} {v.text} appears twice in the index")
                seen.add(v.version)
            self.packages[name] = vs

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls(json.load(f))

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.raw, f, indent=1)

    def versions(self, name):
        """Versions of a package, newest first (empty if the package doesn't exist)."""
        return self.packages.get(name, [])

    def matching(self, name, rng):
        return [v for v in self.versions(name) if rng.contains(v.version)]

    def size(self):
        return len(self.packages), sum(len(v) for v in self.packages.values())


def make_index(packages):
    """packages: {name: [(version, depends, conflicts), ...]} -> index dict."""
    out = {}
    for name, versions in packages.items():
        out[name] = [{"version": v if isinstance(v, str) else format_version(v),
                      "depends": list(d), "conflicts": list(c), "files": []}
                     for v, d, c in versions]
    return {"packages": out}
