"""Versions and version ranges.

A version is "MAJOR.MINOR.PATCH" (missing parts count as 0), compared as
numbers. A range is a comma-separated list of conditions that must all hold:

  *          any version
  >=1.2  >1.2  <=1.2  <1.2  ==1.2  !=1.2
  ^1.2.3     >=1.2.3,<2.0.0   (for 0.x: ^0.2.3 means >=0.2.3,<0.3.0)
  ~1.2.3     >=1.2.3,<1.3.0   (~1 means >=1.0.0,<2.0.0)

A dependency or conflict is written "name RANGE", for example "libz ^1.2"
or "openssl >=3,<4". A bare "name" means any version.
"""

import re

_VERSION = re.compile(r"^\d+(\.\d+){0,2}$")
_COND = re.compile(r"^(>=|<=|==|!=|>|<|\^|~)?\s*(\d+(?:\.\d+){0,2})$")


class SpecError(ValueError):
    pass


def parse_version(text):
    text = text.strip()
    if not _VERSION.match(text):
        raise SpecError(f"Bad version {text!r}: use numbers like 1.2.3")
    parts = [int(p) for p in text.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def format_version(v):
    return ".".join(str(p) for p in v)


class Range:
    """A set of versions given by conditions that must all hold."""

    def __init__(self, text="*"):
        self.text = text.strip() or "*"
        self.conds = []  # (op, version tuple)
        if self.text == "*":
            return
        for part in self.text.split(","):
            part = part.strip()
            m = _COND.match(part)
            if not m:
                raise SpecError(f"Bad version condition {part!r} in {self.text!r}")
            op = m.group(1) or "=="
            nparts = len(m.group(2).split("."))
            v = parse_version(m.group(2))
            if op == "^":
                if v[0] > 0:
                    upper = (v[0] + 1, 0, 0)
                elif v[1] > 0:
                    upper = (0, v[1] + 1, 0)
                else:
                    upper = (0, 0, v[2] + 1)
                self.conds += [(">=", v), ("<", upper)]
            elif op == "~":
                upper = (v[0] + 1, 0, 0) if nparts == 1 else (v[0], v[1] + 1, 0)
                self.conds += [(">=", v), ("<", upper)]
            else:
                self.conds.append((op, v))

    def contains(self, v):
        for op, w in self.conds:
            if op == ">=" and not v >= w:
                return False
            if op == ">" and not v > w:
                return False
            if op == "<=" and not v <= w:
                return False
            if op == "<" and not v < w:
                return False
            if op == "==" and v != w:
                return False
            if op == "!=" and v == w:
                return False
        return True

    def __str__(self):
        return self.text


def parse_requirement(text):
    """'name RANGE' -> (name, Range)."""
    text = text.strip()
    if not text:
        raise SpecError("Empty requirement")
    m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", text)
    if not m:
        raise SpecError(f"Bad requirement {text!r}: expected 'name RANGE'")
    return m.group(1), Range(m.group(2) or "*")
