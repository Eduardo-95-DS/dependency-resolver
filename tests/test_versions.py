import pytest

from depsolve.versions import Range, SpecError, parse_requirement, parse_version


def ok(spec, v):
    return Range(spec).contains(parse_version(v))


@pytest.mark.parametrize("spec,yes,no", [
    ("*", ["0.0.1", "9.9.9"], []),
    (">=1.2", ["1.2.0", "3.0.0"], ["1.1.9"]),
    ("<2", ["1.9.9"], ["2.0.0"]),
    ("^1.2.3", ["1.2.3", "1.9.0"], ["1.2.2", "2.0.0"]),
    ("^0.2.3", ["0.2.3", "0.2.9"], ["0.3.0"]),
    ("^0.0.3", ["0.0.3"], ["0.0.4"]),
    ("~1.2.3", ["1.2.3", "1.2.9"], ["1.3.0"]),
    ("~1", ["1.0.0", "1.9.9"], ["2.0.0"]),
    (">=1,<2,!=1.5", ["1.0.0", "1.4.9"], ["1.5.0", "2.0.0"]),
    ("1.2", ["1.2.0"], ["1.2.1"]),
])
def test_ranges(spec, yes, no):
    assert all(ok(spec, v) for v in yes)
    assert not any(ok(spec, v) for v in no)


def test_requirements_and_errors():
    name, rng = parse_requirement("libz ^1.2")
    assert name == "libz" and str(rng) == "^1.2"
    assert str(parse_requirement("libz")[1]) == "*"
    with pytest.raises(SpecError):
        Range(">=one")
    with pytest.raises(SpecError):
        parse_version("1.2.x")
